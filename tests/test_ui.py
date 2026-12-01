"""Headless smoke tests for the Qt UI."""

import os
import subprocess
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from iris_transcode.core.builder import BuildError, build_convert, validate  # noqa: E402
from iris_transcode.core.config import AppConfig  # noqa: E402
from iris_transcode.core.ffmpeg import find_ffmpeg  # noqa: E402
from iris_transcode.core.presets import CONTAINERS, IMAGE_FORMATS  # noqa: E402
from iris_transcode.core.settings import ConvertSettings  # noqa: E402
from iris_transcode.ui import context as context_mod  # noqa: E402
from iris_transcode.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ctx(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(context_mod, "load_config", lambda: AppConfig(output_dir=str(tmp_path / "out")))
    monkeypatch.setattr(context_mod, "save_config", lambda cfg: None)
    c = context_mod.AppContext()
    deadline = time.time() + 15
    while c.ffmpeg and c.caps is None and time.time() < deadline:
        qapp.processEvents()
    return c


def test_window_builds_and_pages_switch(qapp, ctx):
    win = MainWindow(ctx)
    for i in range(4):
        win.show_page(i)
        assert win.stack.currentIndex() == i


def test_every_container_codec_profile_builds(qapp, ctx):
    """Walk the option panel the way a user would; every reachable combination must be valid."""
    win = MainWindow(ctx)
    opts = win.convert.options
    problems = []
    for key in CONTAINERS:
        opts.container.setCurrentIndex(opts.container.findData(key))
        for i in range(opts.vcodec.count()):
            opts.vcodec.setCurrentIndex(i)
            for j in range(max(1, opts.profile.count())):
                opts.profile.setCurrentIndex(j)
                for m in range(max(1, opts.rate.count())):
                    opts.rate.setCurrentIndex(m)
                    s = opts.get_settings()
                    errors = validate(s)
                    if errors:
                        problems.append((key, s.video_codec, errors))
                        continue
                    try:
                        build_convert(Path("a.mp4"), Path("o"), s, None, ctx.caps, "ffmpeg")
                    except BuildError as exc:
                        if "dispon" not in str(exc):  # missing encoders in this FFmpeg are fine
                            problems.append((key, s.video_codec, str(exc)))
    assert not problems, problems[:5]


def test_settings_roundtrip(qapp, ctx):
    win = MainWindow(ctx)
    opts = win.convert.options
    wanted = ConvertSettings(container="mov", video_codec="prores", video_profile="4444", chroma="444", bit_depth=10,
                             alpha=True, audio_codec="pcm_s24", resolution="1080p", fps="24", color_space="rec709",
                             color_range="limited")
    opts.set_settings(wanted)
    got = opts.get_settings()
    for field in ("container", "video_codec", "video_profile", "chroma", "bit_depth", "alpha", "audio_codec",
                  "resolution", "fps", "color_space", "color_range"):
        assert getattr(got, field) == getattr(wanted, field), field
    img = ConvertSettings(output_kind="sequence", image_format="exr", image_depth=32, image_alpha=True)
    opts.set_settings(img)
    got = opts.get_settings()
    assert (got.output_kind, got.image_format, got.image_depth, got.image_alpha) == ("sequence", "exr", 32, True)
    assert set(IMAGE_FORMATS)  # sanity


@pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg not found")
def test_convert_job_end_to_end(qapp, ctx, tmp_path):
    ffmpeg = find_ffmpeg()
    src = tmp_path / "in.mkv"
    subprocess.run([str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    win = MainWindow(ctx)
    page = win.convert
    page.add_files([str(src)])
    page.options.set_settings(ConvertSettings(container="mov", video_codec="prores", video_profile="proxy",
                                              audio_codec="pcm_s16"))
    page.out.set_path(str(tmp_path / "result"))
    page._start()
    deadline = time.time() + 60
    while time.time() < deadline and not all(j.finished for j in ctx.queue.jobs):
        qapp.processEvents()
        time.sleep(0.05)
    job = ctx.queue.jobs[-1]
    assert job.status == "done", job.error
    assert Path(job.output).exists() and Path(job.output).suffix == ".mov"
    assert win.queue.table.rowCount() == 1
