"""Locating FFmpeg, detecting its capabilities and probing media files."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .paths import bundled_bin_dirs, system_bin_dirs

EXE = ".exe" if os.name == "nt" else ""
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_hidden(cmd: list[str], timeout: float | None = 60, **kwargs) -> subprocess.CompletedProcess:
    """Run a command capturing text output without flashing a console window on Windows."""
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, creationflags=_NO_WINDOW, **kwargs,
    )


def popen_hidden(cmd: list[str], **kwargs) -> subprocess.Popen:
    """Start a process without flashing a console window on Windows."""
    return subprocess.Popen(cmd, creationflags=_NO_WINDOW, **kwargs)


def _nt_suspend(proc: subprocess.Popen, resume: bool) -> None:
    import ctypes

    process_suspend_resume = 0x0800
    k32, ntdll = ctypes.windll.kernel32, ctypes.windll.ntdll
    handle = k32.OpenProcess(process_suspend_resume, False, proc.pid)
    if handle:
        try:
            (ntdll.NtResumeProcess if resume else ntdll.NtSuspendProcess)(handle)
        finally:
            k32.CloseHandle(handle)


def suspend_process(proc: subprocess.Popen) -> None:
    """Freeze a running process (used to pause FFmpeg)."""
    try:
        if os.name == "nt":
            _nt_suspend(proc, resume=False)
        else:
            import signal

            os.kill(proc.pid, signal.SIGSTOP)
    except (OSError, AttributeError):
        pass


def resume_process(proc: subprocess.Popen) -> None:
    """Continue a process frozen by :func:`suspend_process`."""
    try:
        if os.name == "nt":
            _nt_suspend(proc, resume=True)
        else:
            import signal

            os.kill(proc.pid, signal.SIGCONT)
    except (OSError, AttributeError):
        pass


def _candidates() -> list[Path]:
    # The FFmpeg shipped inside the app always wins: it is the full build all codecs are tested against.
    out = [d / f"ffmpeg{EXE}" for d in bundled_bin_dirs()]
    found = shutil.which("ffmpeg")  # running from source / macOS (Homebrew)
    if found:
        out.append(Path(found))
    out += [d / f"ffmpeg{EXE}" for d in system_bin_dirs()]
    return out


def find_ffmpeg() -> Path | None:
    """Return the ffmpeg executable: bundled with the app first, then PATH / package-manager folders."""
    for c in _candidates():
        if c.is_file():
            return c
    return None


def ffprobe_for(ffmpeg: Path) -> Path | None:
    """The ffprobe that sits next to the given ffmpeg (``None`` if missing)."""
    p = ffmpeg.with_name(f"ffprobe{EXE}")
    if p.is_file():
        return p
    found = shutil.which("ffprobe")
    return Path(found) if found else None


@dataclass
class Capabilities:
    """Encoders, muxers, filters and pixel formats supported by an FFmpeg binary."""
    ffmpeg: Path
    version: str = ""
    encoders: set[str] = field(default_factory=set)
    muxers: set[str] = field(default_factory=set)
    filters: set[str] = field(default_factory=set)
    _pix_cache: dict[str, set[str] | None] = field(default_factory=dict, repr=False)

    @classmethod
    def detect(cls, ffmpeg: Path) -> Capabilities:
        """Query an FFmpeg binary for its capabilities (runs ``ffmpeg -encoders`` etc.)."""
        caps = cls(ffmpeg=ffmpeg)
        exe = str(ffmpeg)
        try:
            ver = run_hidden([exe, "-hide_banner", "-version"]).stdout.splitlines()
            caps.version = ver[0] if ver else ""
            caps.encoders = _parse_table(run_hidden([exe, "-hide_banner", "-encoders"]).stdout)
            caps.muxers = _parse_table(run_hidden([exe, "-hide_banner", "-muxers"]).stdout)
            caps.filters = _parse_table(run_hidden([exe, "-hide_banner", "-filters"]).stdout)
        except (OSError, subprocess.SubprocessError):
            pass
        return caps

    def has_encoder(self, name: str) -> bool:
        """True if this FFmpeg can encode with the given encoder name (e.g. ``libx264``)."""
        return name in self.encoders

    def has_filter(self, name: str) -> bool:
        """True if this FFmpeg has the given filter (e.g. ``zscale``)."""
        return name in self.filters

    def pix_fmts(self, encoder: str) -> set[str] | None:
        """Pixel formats an encoder accepts (``None`` if unknown)."""
        if encoder not in self._pix_cache:
            fmts: set[str] | None = None
            try:
                out = run_hidden([str(self.ffmpeg), "-hide_banner", "-h", f"encoder={encoder}"]).stdout
                m = re.search(r"Supported pixel formats:\s*(.+)", out)
                if m:
                    fmts = set(m.group(1).split())
            except (OSError, subprocess.SubprocessError):
                pass
            self._pix_cache[encoder] = fmts
        return self._pix_cache[encoder]


_FLAGS = re.compile(r"[A-Z.|]{1,6}")


def _parse_table(text: str) -> set[str]:
    """Parse the ``flags name description`` tables printed by ``ffmpeg -encoders|-muxers|-filters``."""
    names: set[str] = set()
    for line in text.splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 3 and _FLAGS.fullmatch(parts[0]) and parts[1] != "=":
            names.add(parts[1])
    return names


@dataclass
class MediaInfo:
    """What ffprobe found in a file: streams, size, frame rate, colour, duration..."""
    path: str = ""
    duration: float = 0.0
    format_name: str = ""
    bit_rate: int = 0
    has_video: bool = False
    has_audio: bool = False
    video_codec: str = ""
    width: int = 0
    height: int = 0
    fps: float = 0.0
    pix_fmt: str = ""
    has_alpha: bool = False
    field_order: str = ""  # progressive | tt | bb | tb | bt | unknown (refined from the first frames)
    color_space: str = ""
    color_transfer: str = ""
    color_primaries: str = ""
    color_range: str = ""
    audio_codec: str = ""
    audio_channels: int = 0
    sample_rate: int = 0
    is_image: bool = False

    @property
    def interlaced(self) -> bool:
        """True for interlaced video (two fields per frame)."""
        return self.field_order in ("tt", "bb", "tb", "bt")

    @property
    def top_field_first(self) -> bool:
        """Field dominance of interlaced video (True: top field first)."""
        return self.field_order in ("tt", "tb")

    @property
    def is_hdr(self) -> bool:
        """True for PQ/HLG (HDR) video."""
        return self.color_transfer in ("smpte2084", "arib-std-b67")

    @property
    def is_portrait(self) -> bool:
        """True when the video is taller than wide."""
        return self.height > self.width > 0

    def summary(self) -> str:
        """One-line human description shown under the file list on the Converter page."""
        bits: list[str] = []
        if self.has_video:
            bits.append(f"{self.width}×{self.height}")
            if self.fps:
                bits.append(f"{self.fps:g} fps")
            bits.append(self.video_codec)
            if self.is_hdr:
                bits.append("HDR")
            if self.has_alpha:
                bits.append("alfa")
        if self.has_audio:
            bits.append(f"{self.audio_codec} {self.audio_channels}ch")
        if self.duration:
            bits.append(format_duration(self.duration))
        return " · ".join(bits)


def format_duration(seconds: float) -> str:
    """Seconds → ``H:MM:SS`` (or ``M:SS``)."""
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _frac(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        if "/" in value:
            a, b = value.split("/")
            return float(a) / float(b) if float(b) else 0.0
        return float(value)
    except ValueError:
        return 0.0


def parse_probe(data: dict, path: str = "") -> MediaInfo:
    """Build a :class:`MediaInfo` from ffprobe's JSON output."""
    info = MediaInfo(path=path)
    fmt = data.get("format", {})
    info.duration = float(fmt.get("duration") or 0)
    info.format_name = fmt.get("format_name", "")
    info.bit_rate = int(fmt.get("bit_rate") or 0)
    for st in data.get("streams", []):
        kind = st.get("codec_type")
        if kind == "video" and not info.has_video and not st.get("disposition", {}).get("attached_pic"):
            info.has_video = True
            info.video_codec = st.get("codec_name", "")
            info.width = int(st.get("width") or 0)
            info.height = int(st.get("height") or 0)
            info.fps = _frac(st.get("avg_frame_rate")) or _frac(st.get("r_frame_rate"))
            info.pix_fmt = st.get("pix_fmt", "")
            info.has_alpha = bool(re.match(r"(yuva|gbra|rgba|bgra|argb|abgr|ya\d)", info.pix_fmt)) \
                or st.get("tags", {}).get("alpha_mode") == "1"
            info.field_order = st.get("field_order", "")
            info.color_space = st.get("color_space", "")
            info.color_transfer = st.get("color_transfer", "")
            info.color_primaries = st.get("color_primaries", "")
            info.color_range = st.get("color_range", "")
            if not info.duration:
                info.duration = float(st.get("duration") or 0)
            info.is_image = info.format_name.split(",")[0] in ("image2", "png_pipe", "jpeg_pipe", "webp_pipe", "tiff_pipe") \
                or info.video_codec in ("png", "mjpeg", "webp", "tiff", "bmp", "exr", "dpx", "targa", "jpegxl") and not info.duration
        elif kind == "audio" and not info.has_audio:
            info.has_audio = True
            info.audio_codec = st.get("codec_name", "")
            info.audio_channels = int(st.get("channels") or 0)
            info.sample_rate = int(st.get("sample_rate") or 0)
    return info


def probe(path: str | Path, ffmpeg: Path) -> MediaInfo | None:
    """Run ffprobe on a file; ``None`` if it is not a readable media file."""
    ffprobe = ffprobe_for(ffmpeg)
    if not ffprobe:
        return None
    try:
        res = run_hidden([str(ffprobe), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
        if res.returncode != 0:
            return None
        info = parse_probe(json.loads(res.stdout), str(path))
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    if info.has_video and not info.is_image and info.field_order in ("tt", "bb", "tb", "bt", "unknown"):
        info.field_order = _probe_fields(ffprobe, path) or info.field_order
    return info


def _probe_fields(ffprobe: Path, path: str | Path) -> str | None:
    """Scan type from the first decoded frames ("progressive", "tt" or "bb").

    Container field-order tags are often missing or inconsistent (e.g. MOV), the frames are not.
    """
    try:
        res = run_hidden([str(ffprobe), "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+#5",
                          "-show_entries", "frame=interlaced_frame,top_field_first", "-of", "json", str(path)])
        frames = json.loads(res.stdout).get("frames", []) if res.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    if not frames:
        return None
    fields = [f for f in frames if int(f.get("interlaced_frame") or 0)]
    if len(fields) * 2 < len(frames):
        return "progressive"
    top = sum(int(f.get("top_field_first") or 0) for f in fields)
    return "tt" if top * 2 >= len(fields) else "bb"
