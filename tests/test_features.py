"""Audio-only downloads, translations, config migration and the queue actions."""

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from iris_transcode import i18n  # noqa: E402
from iris_transcode.core import config as config_mod  # noqa: E402
from iris_transcode.core import downloader  # noqa: E402
from iris_transcode.core.ffmpeg import ffprobe_for, find_ffmpeg  # noqa: E402
from iris_transcode.core.jobs import DONE, FAILED, Job, JobQueue  # noqa: E402
from iris_transcode.i18n_data import TABLES  # noqa: E402

FFMPEG = find_ffmpeg()
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not found")


# --------------------------------------------------------------------------- translations
def test_every_ui_string_is_translated():
    from i18n_strings import all_strings

    missing = {lang: [s for s in all_strings() if s not in TABLES[lang]] for lang in ("en", "es")}
    assert not missing["en"] and not missing["es"], missing


def test_translations_keep_placeholders():
    ph = re.compile(r"\{[^}]*\}")
    for lang, table in TABLES.items():
        for pt, text in table.items():
            assert sorted(ph.findall(pt)) == sorted(ph.findall(text)), (lang, pt, text)


def test_tr_switches_language():
    try:
        assert i18n.set_language("en") == "en"
        assert i18n.tr("Limpar erros") == "Clear errors"
        assert i18n.tr("{n} fluxo(s) detectado(s).", n=3) == "3 stream(s) detected."
        i18n.set_language("es")
        assert i18n.tr("Apenas áudio") == "Solo audio"
        assert i18n.tr("texto sem tradução") == "texto sem tradução"
        assert i18n.set_language("xx") in ("pt", "en", "es")  # unknown -> system language
    finally:
        i18n.set_language("pt")
    assert i18n.tr("Limpar erros") == "Limpar erros"


# --------------------------------------------------------------------------- config
def test_config_defaults_and_migration(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "data_dir", lambda: tmp_path)
    cfg = config_mod.AppConfig()
    assert cfg.max_jobs == 4
    assert Path(cfg.output_dir) == config_mod.default_output_dir()
    assert config_mod.default_output_dir().name.lower() in ("downloads", "transferências", "descargas") or \
        config_mod.default_output_dir() == Path.home()
    old = {"output_dir": str(config_mod.legacy_output_dir()), "max_jobs": 2, "theme": "light"}
    (tmp_path / "config.json").write_text(json.dumps(old), encoding="utf-8")
    cfg = config_mod.load_config()
    assert (cfg.max_jobs, cfg.theme, cfg.version) == (4, "light", config_mod.CONFIG_VERSION)
    assert Path(cfg.output_dir) == config_mod.default_output_dir()
    custom = {"output_dir": str(tmp_path / "mine"), "max_jobs": 3, "version": 2}
    (tmp_path / "config.json").write_text(json.dumps(custom), encoding="utf-8")
    cfg = config_mod.load_config()
    assert (cfg.output_dir, cfg.max_jobs) == (str(tmp_path / "mine"), 3)  # user choices are kept


# --------------------------------------------------------------------------- audio
def test_audio_tables_are_consistent():
    for fmt, _label in downloader.AUDIO_FORMATS:
        if fmt == "best":
            continue
        keys = [k for k, _ in downloader.AUDIO_QUALITIES[fmt]]
        assert downloader.AUDIO_DEFAULT_QUALITY[fmt] in keys
        assert len(keys) == len(set(keys))
        assert downloader.AUDIO_SAMPLE_RATES[fmt] or fmt == "opus"


def _probe(path: Path) -> dict:
    out = subprocess.run([str(ffprobe_for(FFMPEG)), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def tone(tmp_path_factory) -> Path:
    src = tmp_path_factory.mktemp("tone") / "tone.mka"
    subprocess.run([str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.5:sample_rate=48000",
                    "-ac", "2", "-c:a", "flac", str(src)], check=True)
    return src


@needs_ffmpeg
@pytest.mark.parametrize("fmt", [f for f, _ in downloader.AUDIO_FORMATS if f != "best"])
def test_every_audio_quality_encodes(fmt, tone, tmp_path):
    """Each format x quality (and every allowed sample rate once) must produce a valid file."""
    problems = []
    rates = [str(r) for r in downloader.AUDIO_SAMPLE_RATES[fmt]] or ["source"]
    for i, (q, _label) in enumerate(downloader.AUDIO_QUALITIES[fmt]):
        rate = rates[i % len(rates)]
        ch = ("source", "1", "2")[i % 3]
        ext, args = downloader.audio_encode_args(fmt, q, rate, ch)
        out = tmp_path / f"{q}.{ext}"
        r = subprocess.run([str(FFMPEG), "-v", "error", "-y", "-i", str(tone), "-vn", *args, str(out)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            problems.append((q, rate, r.stderr.strip()[-200:]))
            continue
        st = _probe(out)["streams"][0]
        if rate != "source" and int(st["sample_rate"]) != int(rate):
            problems.append((q, "rate", st["sample_rate"], rate))
        if ch != "source" and int(st["channels"]) != int(ch):
            problems.append((q, "channels", st["channels"], ch))
    for rate in rates[len(downloader.AUDIO_QUALITIES[fmt]):]:  # rates not covered above
        ext, args = downloader.audio_encode_args(fmt, "", rate)
        r = subprocess.run([str(FFMPEG), "-v", "error", "-y", "-i", str(tone), "-vn", *args, str(tmp_path / f"r{rate}.{ext}")],
                           capture_output=True, text=True)
        if r.returncode != 0:
            problems.append(("rate", rate, r.stderr.strip()[-200:]))
    assert not problems, problems


@needs_ffmpeg
@pytest.mark.parametrize("fmt,codec", [("mp3", "mp3"), ("aiff", "pcm_s24be"), ("ogg", "vorbis"), ("wav", "pcm_s16le")])
def test_audio_only_download_pipeline(fmt, codec, tmp_path, monkeypatch):
    """Runs the real yt-dlp download path on a local file: audio is re-encoded by Iris Transcode's post-processor."""
    src = tmp_path / "Minha musica.mp4"
    subprocess.run([str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    real = downloader.ydl_options
    monkeypatch.setattr(downloader, "ydl_options", lambda o, f: {**real(o, f), "enable_file_urls": True})
    quality = {"aiff": "s24", "ogg": "q5", "mp3": "vbr2", "wav": "s16"}[fmt]
    url = src.as_uri()
    opts = downloader.DownloadOptions(url=url, out_dir=tmp_path / "out", quality="audio", audio_format=fmt,
                                      audio_quality=quality, audio_sample_rate="44100", audio_channels="1",
                                      metadata=True)
    job = Job("download", url, lambda j: None)
    seen: list[float] = []
    job._notify = lambda j: seen.append(j.progress)
    paths = downloader.download(job, opts, FFMPEG)
    assert len(paths) == 1 and paths[0].suffix == f".{fmt}", paths
    st = _probe(paths[0])["streams"]
    assert [s["codec_type"] for s in st] == ["audio"]
    assert (st[0]["codec_name"], int(st[0]["sample_rate"]), st[0]["channels"]) == (codec, 44100, 1)
    assert job.title != url  # took the real title while downloading
    assert not any(p.suffix == ".mp4" for p in (tmp_path / "out").iterdir())  # intermediate removed
    assert seen and max(seen) <= 1.0


# --------------------------------------------------------------------------- queue
def test_queue_remove_and_restart():
    q = JobQueue(1)
    runs = {"n": 0}

    def run(job):
        runs["n"] += 1
        if runs["n"] == 1:
            raise RuntimeError("boom")
        return None

    failed = q.submit(Job("download", "x", run))
    deadline = time.time() + 5
    while not failed.finished and time.time() < deadline:
        time.sleep(0.01)
    assert failed.status == FAILED
    again = q.submit(failed.fresh_copy())
    q.remove(failed)
    while not again.finished and time.time() < deadline:
        time.sleep(0.01)
    assert again.status == DONE and again.id != failed.id
    assert failed not in q.jobs
    q.clear_failed()
    assert again in q.jobs


@pytest.fixture
def ui(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from iris_transcode.core.config import AppConfig
    from iris_transcode.ui import context as context_mod

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(context_mod, "load_config", lambda: AppConfig(output_dir=str(tmp_path / "out")))
    monkeypatch.setattr(context_mod, "save_config", lambda cfg: None)
    return app, context_mod.AppContext()


def _wait(app, cond, secs=5.0):
    deadline = time.time() + secs
    while not cond() and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


def test_queue_page_clear_errors_and_restart(ui):
    from iris_transcode.ui.queue_page import QueuePage

    app, ctx = ui
    page = QueuePage(ctx)
    gate = threading.Event()

    def bad(job):
        raise RuntimeError("falhou")

    def good(job):
        gate.wait(5)
        return None

    j_bad = ctx.submit(Job("download", "ruim", bad))
    j_good = ctx.submit(Job("download", "bom", good))
    _wait(app, lambda: j_bad.finished)
    app.processEvents()
    assert page.table.rowCount() == 2
    page._clear_errors()
    assert page.table.rowCount() == 1 and j_bad not in ctx.queue.jobs
    page._restart(j_good)  # running -> cancelled, then resubmitted automatically
    gate.set()
    _wait(app, lambda: len(ctx.queue.jobs) == 1 and ctx.queue.jobs[0] is not j_good and ctx.queue.jobs[0].finished)
    assert page.table.rowCount() == 1
    assert ctx.queue.jobs[0].title == "bom" and ctx.queue.jobs[0].status == DONE


def test_window_in_every_language_and_close_to_tray(ui):
    from iris_transcode.ui.main_window import MainWindow

    app, ctx = ui
    try:
        for lang, word in (("en", "Download"), ("es", "Descargar"), ("pt", "Baixar")):
            i18n.set_language(lang)
            win = MainWindow(ctx)
            assert win._nav[0].text() == word
            win.download.mode.set_value("audio", emit=True)
            assert win.download.form.isRowVisible(win.download.audio_q)
            win.dispose()
    finally:
        i18n.set_language("pt")
    ctx.config.close_action = "tray"
    win = MainWindow(ctx)
    win.show()
    win.close()
    app.processEvents()
    if win.tray:  # no system tray on some CI machines
        assert not win.isVisible() and not win._quitting
    win.dispose()
