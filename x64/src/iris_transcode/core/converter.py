"""Run FFmpeg conversions with progress reporting and cancellation."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from ..i18n import tr
from .builder import BuildError, BuildResult, build_convert, effective_duration
from .ffmpeg import Capabilities, MediaInfo, popen_hidden, probe, resume_process, suspend_process
from .hwaccel import RenderPolicy
from .jobs import Cancelled, Job
from .settings import ConvertSettings

_KV = re.compile(r"^(out_time_us|out_time_ms|speed|frame|fps|total_size|progress)=(.*)$")


def speed_text(fps: float, written: int, elapsed: float, frames: int = 0) -> str:
    """Readable processing speed for the queue: frames per second for video, else KB/MB per second written (audio)."""
    if frames > 0:  # video output
        if fps < 0.5:
            return ""
        return f"{fps:.1f} fps" if fps < 10 else f"{fps:.0f} fps"
    if written >= 64 * 1024 and elapsed >= 1.0:
        from .downloader import human_bytes

        return f"{human_bytes(written / elapsed)}/s"
    return ""


class ConvertError(RuntimeError):
    """FFmpeg exited with an error; the message holds the last lines FFmpeg printed."""
    pass


def run_commands(
    result: BuildResult,
    duration: float,
    on_progress: Callable[[float, str], None],
    cancel: threading.Event,
    paused: Callable[[], bool] | None = None,
) -> None:
    """Execute the commands of a :class:`BuildResult` sequentially (2-pass aware).

    ``on_progress(fraction, speed)`` is called as FFmpeg reports progress; setting ``cancel`` stops FFmpeg and
    removes the partial output; while ``paused()`` returns True the FFmpeg process is suspended.
    """
    total = len(result.commands)
    if result.make_dir:
        result.make_dir.mkdir(parents=True, exist_ok=True)
    for idx, cmd in enumerate(result.commands):
        tail: deque[str] = deque(maxlen=25)
        proc = popen_hidden(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            cwd=tempfile.gettempdir(),  # some encoders (libxvid 2-pass) drop temp files in the cwd
        )

        def _watch(p: subprocess.Popen = proc) -> None:
            suspended = False
            while p.poll() is None:
                if cancel.wait(0.3):
                    if suspended:
                        resume_process(p)
                    p.terminate()
                    return
                want = bool(paused and paused())
                if want != suspended:
                    (suspend_process if want else resume_process)(p)
                    suspended = want

        threading.Thread(target=_watch, daemon=True).start()
        fps, frames, written, t0 = 0.0, 0, 0, time.monotonic()
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            m = _KV.match(line)
            if not m:
                if line:
                    tail.append(line)
                continue
            key, val = m.groups()
            val = val.strip()
            if key == "fps":
                try:
                    fps = float(val)
                except ValueError:
                    fps = 0.0
            elif key == "frame" and val.isdigit():
                frames = int(val)
            elif key == "total_size" and val.isdigit():
                written = int(val)
            elif key in ("out_time_us", "out_time_ms") and duration > 0 and val.lstrip("-").isdigit():
                done = max(0, int(val)) / 1_000_000
                frac = min(done / duration, 1.0)
                on_progress((idx + frac) / total, speed_text(fps, written, time.monotonic() - t0, frames))
        code = proc.wait()
        if cancel.is_set():
            _cleanup(result)
            raise Cancelled()
        if code != 0:
            _cleanup(result)
            raise ConvertError("\n".join(tail) or tr("FFmpeg terminou com código {code}", code=code))
    _cleanup_passlogs(result)


def _cleanup(result: BuildResult) -> None:
    target = result.make_dir or result.output
    try:
        if result.make_dir:
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    except OSError:
        pass
    _cleanup_passlogs(result)


def _cleanup_passlogs(result: BuildResult) -> None:
    for cmd in result.commands:
        for flag in ("-passlogfile", "-passlogfile:v"):
            if flag in cmd:
                idx = cmd.index(flag)
                if idx + 1 < len(cmd):
                    base = Path(cmd[idx + 1])
                    for f in base.parent.glob(base.name + "*"):
                        try:
                            f.unlink()
                        except OSError:
                            pass


def convert_file(
    job: Job, src: Path, out_dir: Path, settings: ConvertSettings, ffmpeg: Path, caps: Capabilities | None,
    progress_scale: tuple[float, float] = (0.0, 1.0), info: MediaInfo | None = None,
    render: RenderPolicy | None = None,
) -> Path:
    """Convert one file inside a job; ``progress_scale`` maps progress into a sub-range of the job.

    ``render`` (Settings → Renderização) may encode the video on the GPU; if the GPU encode fails (driver error, no
    free encoder session...) the same conversion runs again on the CPU.
    """
    src, out_dir = src.absolute(), out_dir.absolute()
    out_dir.mkdir(parents=True, exist_ok=True)
    info = info or probe(src, ffmpeg)
    if info is not None and info.is_image and settings.output_kind == "media":
        raise BuildError(tr("Imagem estática não pode ser convertida em vídeo. Escolha “Imagem” ou “Sequência de imagens”."))
    if info is not None and info.duration and not job.media_duration:
        job.update(media_duration=info.duration)
    result = build_convert(src, out_dir, settings, info, caps, str(ffmpeg), render=render)
    duration = effective_duration(settings, info)
    lo, hi = progress_scale

    def on_progress(frac: float, speed: str) -> None:
        job.update(progress=lo + (hi - lo) * frac, speed=speed)

    def announce(res: BuildResult, note: str = "") -> None:
        msg = tr("Convertendo") + (tr(" (2 passagens)") if len(res.commands) > 1 else "")
        if res.gpu:
            msg += f" ({res.gpu.label})"
        if note or res.warnings:
            msg += " — " + (note or res.warnings[0])
        job.update(message=msg)

    announce(result)
    try:
        run_commands(result, duration, on_progress, job.cancel_event, job.is_paused)
    except ConvertError:
        if result.fallback is None or job.cancel_event.is_set():
            raise
        result = result.fallback
        job.update(progress=lo, speed="")
        announce(result, tr("a GPU falhou; refazendo na CPU"))
        run_commands(result, duration, on_progress, job.cancel_event, job.is_paused)
    return result.output
