"""Error codes, error log, pause/resume, unlimited queue, XML presets and duplicate file names."""

import os
import subprocess
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from iris_transcode.core import downloader, errorlog, errors  # noqa: E402
from iris_transcode.core.builder import BuildResult  # noqa: E402
from iris_transcode.core.converter import ConvertError, run_commands  # noqa: E402
from iris_transcode.core.ffmpeg import find_ffmpeg  # noqa: E402
from iris_transcode.core.jobs import CANCELLED, DONE, FAILED, RUNNING, Job, JobQueue  # noqa: E402
from iris_transcode.core.presetio import PresetFileError, UserPreset, export_presets, import_presets  # noqa: E402
from iris_transcode.core.settings import ConvertSettings  # noqa: E402

FFMPEG = find_ffmpeg()
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not found")


def _wait(cond, secs=10.0):
    deadline = time.time() + secs
    while not cond() and time.time() < deadline:
        time.sleep(0.02)
    return cond()


# --------------------------------------------------------------------------- error codes
@pytest.mark.parametrize("raw,code", [
    ("ERROR: [youtube] x: Sign in to confirm you're not a bot. Use --cookies", "DL-101"),
    ("ERROR: [youtube] x: Private video", "DL-102"),
    ("ERROR: unable to download: HTTP Error 403: Forbidden", "DL-108"),
    ("HTTP Error 404: Not Found", "DL-107"),
    ("HTTP Error 429: Too Many Requests", "DL-110"),
    ("ERROR: Unsupported URL: https://example.com", "DL-105"),
    ("This live stream recording is not available.", "DL-113"),
    ("Requested format is not available", "DL-112"),
    ("<urlopen error [Errno 11001] getaddrinfo failed>", "NET-502"),
    ("[Errno 28] No space left on device", "IO-401"),
    ("something nobody has seen", "DL-100"),
])
def test_download_errors_get_codes(raw, code):
    info = errors.classify_text(raw, "download")
    assert info.code == code
    assert info.cause and info.title
    text = info.format()
    assert text.startswith(f"[{code}] ") and "Possível causa:" in text


def test_exception_classification():
    assert errors.classify(OSError(13, "Permission denied")).code == "IO-402"
    assert errors.classify(ConvertError("Conversion failed!")).code == "FF-203"
    assert errors.classify(downloader.DownloadFailure("HTTP Error 403")).code == "DL-108"
    assert errors.classify(ValueError("boom")).code == "GEN-900"
    codes = [e.code for e in errors.CATALOG]
    assert len(codes) == len(set(codes))


def test_failed_job_carries_code_and_is_logged(tmp_path):
    logged = []
    q = JobQueue(2, on_failed=lambda j: logged.append(errorlog.append(j, tmp_path)))

    def run(job):
        job.update(progress=0.5, media_duration=3600)
        raise downloader.DownloadFailure("ERROR: HTTP Error 403: Forbidden")

    job = q.submit(Job("download", "Meu vídeo", run, source="https://example.com/v"))
    assert _wait(lambda: job.finished and logged)
    assert job.status == FAILED and job.error_code == "DL-108" and job.error_cause
    assert job.message.startswith("DL-108")
    text = (tmp_path / errorlog.LOG_NAME).read_text(encoding="utf-8")
    for needle in ("Meu vídeo", "https://example.com/v", "DL-108", "01:00:00", "00:30:00", "Possível causa:",
                   "Início:", "Erro:"):
        assert needle in text, needle


# --------------------------------------------------------------------------- queue limits / pause
def test_zero_means_no_limit():
    gate = threading.Event()
    q = JobQueue(0)
    jobs = [q.submit(Job("convert", str(i), lambda j: gate.wait(5))) for i in range(12)]
    assert _wait(lambda: all(j.status == RUNNING for j in jobs))
    gate.set()
    assert _wait(lambda: all(j.status == DONE for j in jobs))


def test_limit_is_respected_and_can_change():
    gate = threading.Event()
    q = JobQueue(2)
    jobs = [q.submit(Job("convert", str(i), lambda j: gate.wait(5))) for i in range(5)]
    assert _wait(lambda: sum(j.status == RUNNING for j in jobs) == 2)
    time.sleep(0.2)
    assert sum(j.status == RUNNING for j in jobs) == 2
    q.set_limit(0)
    assert _wait(lambda: all(j.status == RUNNING for j in jobs))
    gate.set()
    assert _wait(lambda: all(j.finished for j in jobs))


def test_pause_queued_and_running_jobs():
    steps = []

    def run(job):
        for i in range(30):
            job.wait_if_paused()
            job.check_cancel()
            steps.append((job.title, i))
            time.sleep(0.02)

    q = JobQueue(1)
    a = q.submit(Job("convert", "a", run))
    b = q.submit(Job("convert", "b", run))
    b.pause()  # queued + paused: must not start even when the slot frees up
    assert _wait(lambda: len(steps) >= 3)
    a.pause()
    time.sleep(0.15)
    n = len(steps)
    time.sleep(0.3)
    assert len(steps) == n and a.status == RUNNING and a.paused  # really paused
    a.resume()
    assert _wait(lambda: a.status == DONE)
    time.sleep(0.3)
    assert b.status != DONE and not any(t == "b" for t, _ in steps)
    b.resume()
    assert _wait(lambda: b.status == DONE)
    c = q.submit(Job("convert", "c", run))
    assert _wait(lambda: c.status == RUNNING)
    c.pause()
    c.cancel()  # cancelling a paused job must not hang
    assert _wait(lambda: c.status == CANCELLED)


@needs_ffmpeg
def test_pause_suspends_ffmpeg(tmp_path):
    out = tmp_path / "o.mkv"
    cmd = [str(FFMPEG), "-v", "error", "-y", "-re", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=3",
           "-c:v", "ffv1", "-progress", "pipe:1", "-nostats", str(out)]
    paused = {"on": False}
    seen: list[float] = []
    t = threading.Thread(target=run_commands, args=(BuildResult([cmd], out), 3.0, lambda f, s: seen.append(f),
                                                     threading.Event(), lambda: paused["on"]))
    t0 = time.time()
    t.start()
    assert _wait(lambda: seen and seen[-1] > 0.1, 5)
    paused["on"] = True
    time.sleep(0.6)
    frozen = seen[-1]
    time.sleep(1.2)
    assert seen[-1] - frozen < 0.05  # no progress while suspended
    paused["on"] = False
    t.join(15)
    assert not t.is_alive() and out.exists()
    assert time.time() - t0 > 3.8  # real time (-re) + the pause


# --------------------------------------------------------------------------- XML presets
def test_preset_xml_roundtrip(tmp_path):
    a = UserPreset("YouTube 1080p", "H.264", ConvertSettings(container="mp4", video_codec="h264", quality=21,
                                                             resolution="1080p", alpha=False, trim_start="00:01"))
    b = UserPreset("Áudio & <WAV>", "PCM", ConvertSettings(container="wav", video_codec="none", audio_codec="pcm_s24"))
    path = tmp_path / "p.xml"
    export_presets(path, [a, b])
    text = path.read_text(encoding="utf-8")
    assert "<IrisTranscodePresets" in text and "trim_start" not in text
    got = import_presets(path)
    assert [p.name for p in got] == ["YouTube 1080p", "Áudio & <WAV>"]
    assert (got[0].settings.container, got[0].settings.quality, got[0].settings.alpha) == ("mp4", 21, False)
    assert got[0].settings.trim_start == ""
    assert got[1].settings.audio_codec == "pcm_s24"


def test_preset_xml_rejects_other_files(tmp_path):
    bad = tmp_path / "x.xml"
    bad.write_text("<html><body/></html>", encoding="utf-8")
    with pytest.raises(PresetFileError):
        import_presets(bad)
    bad.write_text("not xml", encoding="utf-8")
    with pytest.raises(PresetFileError):
        import_presets(bad)
    partial = tmp_path / "y.xml"
    partial.write_text('<IrisTranscodePresets version="1"><Preset name="p"><Setting name="quality" type="int">abc</Setting>'
                       '<Setting name="unknown" type="str">1</Setting><Setting name="container" type="str">mkv</Setting>'
                       "</Preset></IrisTranscodePresets>", encoding="utf-8")
    p = import_presets(partial)[0]
    assert p.settings.container == "mkv" and p.settings.quality == ConvertSettings().quality


# --------------------------------------------------------------------------- duplicates
def test_unique_suffix(tmp_path):
    stem = tmp_path / "Vídeo"
    assert downloader.unique_suffix(stem, "mp4", set()) == ""
    (tmp_path / "Vídeo.mp4").write_bytes(b"")
    assert downloader.unique_suffix(stem, "mp4", set()) == "(2)"
    assert downloader.unique_suffix(stem, "mp3", set()) == ""
    for n in (2, 3, 4):
        (tmp_path / f"Vídeo({n}).mp4").write_bytes(b"")
    assert downloader.unique_suffix(stem, "mp4", set()) == "(5)"
    assert downloader.unique_suffix(stem, "mp4", {str(tmp_path / "Vídeo(5).mp4").lower()}) == "(6)"


@needs_ffmpeg
def test_downloading_the_same_video_numbers_the_copies(tmp_path, monkeypatch):
    src = tmp_path / "Clipe.mp4"
    subprocess.run([str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    real = downloader.ydl_options
    monkeypatch.setattr(downloader, "ydl_options", lambda o, f: {**real(o, f), "enable_file_urls": True})
    out = tmp_path / "out"
    names = []
    for _ in range(3):
        opts = downloader.DownloadOptions(url=src.as_uri(), out_dir=out, quality="audio", audio_format="mp3", metadata=False)
        paths = downloader.download(Job("download", "x", lambda j: None), opts, FFMPEG)
        names.append(paths[0].name)
    assert names == ["Clipe.mp3", "Clipe(2).mp3", "Clipe(3).mp3"], names
    assert not downloader._reserved_names


# --------------------------------------------------------------------------- UI
@pytest.fixture
def ctx(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from iris_transcode.core.config import AppConfig
    from iris_transcode.ui import context as context_mod

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(context_mod, "load_config", lambda: AppConfig(output_dir=str(tmp_path / "out")))
    monkeypatch.setattr(context_mod, "save_config", lambda cfg: None)
    return context_mod.AppContext()


def test_converter_has_no_advanced_tab_and_ignores_trims(ctx):
    from iris_transcode.ui.convert_options import ConvertOptions

    opts = ConvertOptions(ctx)
    tabs = [opts.tabs.tabText(i) for i in range(opts.tabs.count())]
    assert "Avançado" not in tabs and len(tabs) == 4
    opts.set_settings(ConvertSettings(trim_start="00:00:05", trim_end="00:00:09", extra_args="-an"))
    s = opts.get_settings()
    assert (s.trim_start, s.trim_end, s.extra_args) == ("", "", "")
    ctx.config.last_convert = ConvertSettings(trim_start="1").to_dict()
    assert ctx.config.convert_settings().trim_start == ""


def test_saved_presets_show_in_the_list(ctx):
    from iris_transcode.ui.convert_options import ConvertOptions

    opts = ConvertOptions(ctx)
    opts._store_user_presets([UserPreset("Meu MOV", "", ConvertSettings(container="mov", video_codec="prores"))])
    idx = opts.preset.findData("u:0")
    assert idx > 0 and "Meu MOV" in opts.preset.itemText(idx)
    opts._apply_preset(idx)
    assert opts.get_settings().container == "mov" and opts.get_settings().video_codec == "prores"


def test_settings_unlimited_and_error_log(ctx, tmp_path):
    from iris_transcode.ui.settings_page import SettingsPage

    page = SettingsPage(ctx)
    page.max_jobs.setValue(0)
    assert page.max_jobs.text() == "Sem limite"
    page.log_enabled.setChecked(True)
    page.log_dir.set_path(str(tmp_path / "logs"))
    page._save()
    assert ctx.config.max_jobs == 0 and ctx.queue.limit == 0
    assert ctx.config.error_log_enabled and ctx.config.error_log_folder == tmp_path / "logs"
    job = ctx.submit(Job("convert", "arquivo.mov", lambda j: (_ for _ in ()).throw(ConvertError("Conversion failed!")),
                         source="C:/x/arquivo.mov"))
    assert _wait(lambda: (tmp_path / "logs" / errorlog.LOG_NAME).exists())
    assert job.error_code == "FF-203"
    assert "arquivo.mov" in (tmp_path / "logs" / errorlog.LOG_NAME).read_text(encoding="utf-8")


def test_queue_menu_pause_resume_toggle(ctx):
    from iris_transcode.ui.queue_page import QueuePage

    page = QueuePage(ctx)
    gate = threading.Event()
    job = ctx.submit(Job("download", "longo", lambda j: (gate.wait(5), j.wait_if_paused())))
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    assert _wait(lambda: (app.processEvents(), job.status == RUNNING)[1])
    job.pause()
    app.processEvents()
    row = page._row_of(job.id)
    assert page.table.item(row, 2).text() == "Pausado"
    job.resume()
    gate.set()
    assert _wait(lambda: (app.processEvents(), job.status == DONE)[1])


def test_every_error_message_is_translated():
    from iris_transcode.i18n_data import TABLES

    texts = [t for e in errors.CATALOG for t in (e.title, e.cause)]
    texts += [t for _c, title, cause in errors._DEFAULTS.values() for t in (title, cause)]
    for lang in ("en", "es"):
        missing = [t for t in texts if t not in TABLES[lang]]
        assert not missing, (lang, missing)
