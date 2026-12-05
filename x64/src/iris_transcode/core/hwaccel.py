"""GPU (hardware) video encoding: which encoders really work on this computer, and how to drive them.

FFmpeg builds list every vendor's GPU encoders whether or not that hardware / driver is present, so a listed
encoder proves nothing. :func:`detect` runs a tiny real test encode per encoder and bit depth and keeps only what
works; the result is cached per FFmpeg version + GPU/driver fingerprint, so it only runs again when one changes.

Only *encoding* moves to the GPU: decoding and every filter (scaling, colour, tone mapping, deinterlacing) stay on
the CPU, so all the existing options keep working exactly as before.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .ffmpeg import Capabilities, run_hidden
from .paths import data_dir

PROBE_VERSION = 1  # bump when the test encode changes, to invalidate old caches
RENDER_MODES: tuple[tuple[str, str], ...] = (
    ("auto", "Automático (recomendado)"),
    ("gpu", "GPU (placa de vídeo)"),
    ("cpu", "CPU (processador)"),
)
GPU_CODECS = ("h264", "hevc", "av1")  # codecs (keys of presets.VIDEO_CODECS) that have GPU encoders
CODEC_LABELS = {"h264": "H.264", "hevc": "HEVC", "av1": "AV1"}
_SPEEDS = ("fastest", "fast", "medium", "slow", "slowest")
_PLATFORM = "win32" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else sys.platform


@dataclass(frozen=True)
class HwFamily:
    """One GPU encoding API (a vendor SDK or an OS framework) and its encoder per codec."""
    key: str
    label: str
    encoders: dict[str, str]  # codec key -> FFmpeg encoder
    platforms: tuple[str, ...]
    auto: bool = True  # may be picked by “Automático” (False: only when the user chooses it)
    extra: tuple[str, ...] = ()  # always passed with the encoder


FAMILIES: tuple[HwFamily, ...] = (  # priority order for “Automático”
    HwFamily("nvenc", "NVIDIA NVENC", {"h264": "h264_nvenc", "hevc": "hevc_nvenc", "av1": "av1_nvenc"}, ("win32", "linux")),
    HwFamily("qsv", "Intel Quick Sync", {"h264": "h264_qsv", "hevc": "hevc_qsv", "av1": "av1_qsv"}, ("win32", "linux")),
    HwFamily("amf", "AMD AMF", {"h264": "h264_amf", "hevc": "hevc_amf", "av1": "av1_amf"}, ("win32", "linux")),
    HwFamily("vaapi", "VA-API", {"h264": "h264_vaapi", "hevc": "hevc_vaapi", "av1": "av1_vaapi"}, ("linux",)),
    # Media Foundation: generic Windows path. Without -hw_encoding it may silently use a software encoder.
    HwFamily("mf", "Media Foundation", {"h264": "h264_mf", "hevc": "hevc_mf", "av1": "av1_mf"}, ("win32",),
             auto=False, extra=("-hw_encoding", "1")),
)
FAMILY_BY_KEY = {f.key: f for f in FAMILIES}
HW_ENCODERS = {enc: fam for fam in FAMILIES for enc in fam.encoders.values()}


def family_of(encoder: str) -> HwFamily | None:
    """The GPU family of an FFmpeg encoder name (``None`` for CPU encoders)."""
    return HW_ENCODERS.get(encoder)


# --------------------------------------------------------------------------- #
# Detection result
# --------------------------------------------------------------------------- #


@dataclass
class HwProbe:
    """What works on this computer: GPU encoders with their bit depths, plus the GPUs found."""
    encoders: dict[str, list[int]] = field(default_factory=dict)  # encoder -> working bit depths (8, 10)
    devices: dict[str, str] = field(default_factory=dict)  # family -> device path (VA-API render node)
    gpus: list[str] = field(default_factory=list)  # human-readable adapter names
    cached: bool = False

    def families(self) -> list[HwFamily]:
        """Families with at least one working encoder, in priority order."""
        return [f for f in FAMILIES if any(e in self.encoders for e in f.encoders.values())]

    def codecs_of(self, family: HwFamily) -> list[str]:
        """Codec keys this family can encode here (e.g. ``["h264", "hevc"]``)."""
        return [c for c in GPU_CODECS if family.encoders.get(c) in self.encoders]

    def depths(self, encoder: str) -> list[int]:
        return self.encoders.get(encoder, [])

    def summary(self) -> str:
        """``H.264, HEVC (AMD AMF) · H.264 (Media Foundation)`` — empty when nothing works."""
        parts = []
        for fam in self.families():
            names = []
            for c in self.codecs_of(fam):
                names.append(CODEC_LABELS[c] + (" 10-bit" if 10 in self.depths(fam.encoders[c]) else ""))
            parts.append(f"{', '.join(names)} ({fam.label})")
        return " · ".join(parts)

    def to_dict(self) -> dict:
        return {"encoders": self.encoders, "devices": self.devices, "gpus": self.gpus}

    @classmethod
    def from_dict(cls, data: dict) -> HwProbe:
        enc = {str(k): sorted(int(d) for d in v) for k, v in dict(data.get("encoders") or {}).items() if k in HW_ENCODERS}
        return cls(encoders=enc, devices={str(k): str(v) for k, v in dict(data.get("devices") or {}).items()},
                   gpus=[str(g) for g in data.get("gpus") or []])


# --------------------------------------------------------------------------- #
# Render policy (what the user chose in Settings + what was detected)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class HwChoice:
    """The GPU encoder picked for one encode."""
    family: HwFamily
    codec: str
    encoder: str
    device: str = ""

    @property
    def label(self) -> str:
        """Short text for the queue, e.g. ``GPU · AMD AMF``."""
        return f"GPU · {self.family.label}"


@dataclass(frozen=True)
class RenderPolicy:
    """``mode``: auto | gpu | cpu; ``family``: preferred GPU family key or ``"auto"``; ``probe``: detection result."""
    mode: str = "cpu"
    family: str = "auto"
    probe: HwProbe | None = None

    def choose(self, codec: str, depth: int, speed: str = "medium") -> tuple[HwChoice | None, str]:
        """GPU encoder for ``codec`` at ``depth`` bits, or ``(None, reason)`` to encode on the CPU.

        ``reason`` is empty when the CPU is simply the user's choice (CPU mode, or “Automático” deciding the CPU is
        the better fit); otherwise it explains why the GPU could not be used.
        """
        if self.mode not in ("auto", "gpu") or self.probe is None:
            return None, ""
        if self.mode == "auto" and speed in ("slow", "slowest"):
            return None, ""  # the user asked for maximum compression: software encoders still win there
        families = self.probe.families()
        if self.family != "auto":
            chosen = [f for f in families if f.key == self.family]
            families = chosen + [f for f in families if f.key != self.family]  # the chosen one may be gone
        elif self.mode == "auto":
            families = [f for f in families if f.auto]
        if not families:
            return None, "nogpu"
        with_codec = [f for f in families if f.encoders.get(codec) in self.probe.encoders]
        if not with_codec:
            return None, "codec"
        for fam in with_codec:
            enc = fam.encoders[codec]
            if depth in self.probe.depths(enc):
                return HwChoice(fam, codec, enc, self.probe.devices.get(fam.key, "")), ""
        return None, "depth"


# --------------------------------------------------------------------------- #
# FFmpeg arguments for a GPU encode
# --------------------------------------------------------------------------- #


def _to51(q: int, codec: str) -> int:
    """CRF-like quality (0-51, or 0-63 for AV1) → 1-51."""
    if codec == "av1":
        q = round(q * 51 / 63)
    return max(1, min(51, q))


# Constant-QP encoders (AMF, VA-API) spend more bits than CRF at the same number for about the same quality
# (SSIM measured on h264_amf vs libx264): shift the quantizer a little so file sizes stay comparable.
CQP_OFFSET = 2


def _to255(q: int, codec: str) -> int:
    """AV1 quality 0-63 → the 0-255 quantizer index some AV1 GPU encoders use."""
    return max(1, min(255, round(q * 255 / 63))) if codec == "av1" else max(1, min(51, q))


def pre_input_args(choice: HwChoice) -> list[str]:
    """Global options placed before ``-i`` (VA-API needs a device to upload frames to)."""
    if choice.family.key == "vaapi":
        return ["-init_hw_device", f"vaapi=iris:{choice.device or '/dev/dri/renderD128'}", "-filter_hw_device", "iris"]
    return []


def filter_tail(choice: HwChoice) -> list[str]:
    """Filters appended after ``format=nv12|p010le`` (VA-API: move the frames to the GPU)."""
    return ["hwupload"] if choice.family.key == "vaapi" else []


def pix_fmt(depth: int) -> str:
    """Pixel format the GPU encoders take from system memory."""
    return "p010le" if depth == 10 else "nv12"


def rate_args(choice: HwChoice, mode: str, quality: int, kbps: int) -> list[str]:
    """Rate control: ``crf`` (constant quality, CRF-like ``quality``), ``vbr`` or ``cbr`` (``kbps``)."""
    fam, codec = choice.family.key, choice.codec
    b, peak, buf = f"{kbps}k", f"{kbps * 3 // 2}k", f"{kbps * 2}k"
    if fam == "nvenc":
        if mode == "crf":
            return ["-rc", "vbr", "-cq", str(_to51(quality, codec)), "-b:v", "0"]
        if mode == "cbr":
            return ["-rc", "cbr", "-b:v", b, "-maxrate", b, "-bufsize", buf]
        return ["-rc", "vbr", "-b:v", b, "-maxrate", peak, "-bufsize", buf]
    if fam == "qsv":
        if mode == "crf":
            return ["-global_quality", str(_to51(quality, codec))]
        if mode == "cbr":
            return ["-b:v", b, "-maxrate", b, "-bufsize", buf]
        return ["-b:v", b, "-maxrate", peak, "-bufsize", buf]
    if fam == "amf":
        if mode == "crf":
            q = _to255(quality + CQP_OFFSET, codec)
            step = 8 if codec == "av1" else 2
            args = ["-rc", "cqp", "-qp_i", str(max(0, q - step)), "-qp_p", str(q)]
            return args + (["-qp_b", str(min(51, q + 2))] if codec == "h264" else [])
        if mode == "cbr":
            return ["-rc", "cbr", "-b:v", b, "-maxrate", b, "-bufsize", buf]
        return ["-rc", "vbr_peak", "-b:v", b, "-maxrate", peak, "-bufsize", buf]
    if fam == "vaapi":
        if mode == "crf":
            return ["-rc_mode", "CQP", "-qp", str(_to255(quality + CQP_OFFSET, codec))]
        if mode == "cbr":
            return ["-rc_mode", "CBR", "-b:v", b, "-maxrate", b, "-bufsize", buf]
        return ["-rc_mode", "VBR", "-b:v", b, "-maxrate", peak, "-bufsize", buf]
    if fam == "mf":
        if mode == "crf":
            return ["-rate_control", "quality", "-quality", str(max(1, min(100, round(100 - _to51(quality, codec) * 100 / 51))))]
        return ["-rate_control", "cbr" if mode == "cbr" else "u_vbr", "-b:v", b]
    return ["-b:v", b]


def speed_args(choice: HwChoice, level: str) -> list[str]:
    """The common 5-step speed scale (fastest … slowest) as the encoder's own preset."""
    i = _SPEEDS.index(level) if level in _SPEEDS else 2
    fam = choice.family.key
    if fam == "nvenc":
        return ["-preset", ("p1", "p2", "p4", "p6", "p7")[i], "-tune", "hq"]
    if fam == "qsv":
        return ["-preset", ("veryfast", "faster", "medium", "slow", "veryslow")[i]]
    if fam == "amf":
        return ["-quality", ("speed", "speed", "balanced", "quality", "quality")[i]]
    return []


def encoder_args(choice: HwChoice, mode: str, quality: int, kbps: int, speed: str) -> list[str]:
    """``-c:v <encoder>`` plus rate control and speed preset."""
    return ["-c:v", choice.encoder, *choice.family.extra, *rate_args(choice, mode, quality, kbps), *speed_args(choice, speed)]


# --------------------------------------------------------------------------- #
# Detection
# --------------------------------------------------------------------------- #


_VENDORS = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}


def _windows_gpus() -> list[tuple[str, str]]:
    """(adapter name, driver version) of every display adapter, read from the registry (no subprocess)."""
    import winreg

    out: list[tuple[str, str]] = []
    path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not sub.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub) as k:
                    desc = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                    try:
                        ver = str(winreg.QueryValueEx(k, "DriverVersion")[0])
                    except OSError:
                        ver = ""
            except OSError:
                continue
            out.append((desc, ver))
    return out


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def linux_render_nodes() -> list[tuple[str, str, str]]:
    """(``/dev/dri/renderD*``, readable name, kernel driver) of every GPU render node."""
    out: list[tuple[str, str, str]] = []
    for node in sorted(Path("/sys/class/drm").glob("renderD*")):
        dev = node / "device"
        vendor, device = _read(dev / "vendor"), _read(dev / "device")
        try:
            driver = Path(os.readlink(dev / "driver")).name
        except OSError:
            driver = ""
        label = _VENDORS.get(vendor, "GPU") if vendor else "GPU"
        name = (f"{label} [{vendor[2:]}:{device[2:]}]" if vendor else "GPU") + (f" ({driver})" if driver else "")
        out.append((f"/dev/dri/{node.name}", name, driver))
    return out


def gpu_fingerprint() -> tuple[list[str], str]:
    """(readable GPU names, fingerprint of adapters + drivers) — a driver update changes the fingerprint."""
    names: list[str] = []
    bits: list[str] = []
    if _PLATFORM == "win32":
        for desc, ver in _windows_gpus():
            bits.append(f"{desc}|{ver}")
            if not desc.lower().startswith("microsoft "):  # basic / remote display adapters
                names.append(desc)
    elif _PLATFORM == "linux":
        for path, name, driver in linux_render_nodes():
            if not name.startswith("GPU "):  # virtual nodes (containers, vgem…) have no PCI vendor: test, don't list
                names.append(name)
            bits.append(f"{path}|{name}|{_read(Path('/sys/module') / driver / 'version') if driver else ''}")
        bits.append(_read(Path("/proc/driver/nvidia/version")).split("\n")[0])
    return names, "\n".join(bits)


def _test_cmd(ffmpeg: Path, fam: HwFamily, encoder: str, depth: int, device: str) -> list[str]:
    cmd = [str(ffmpeg), "-hide_banner", "-nostdin", "-v", "error"]
    if fam.key == "vaapi":
        cmd += ["-init_hw_device", f"vaapi=iris:{device}", "-filter_hw_device", "iris"]
    # 640x360: some encoders refuse small frames (Media Foundation HEVC fails at 256x144)
    cmd += ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30", "-frames:v", "10"]
    if fam.key == "vaapi":
        cmd += ["-vf", f"format={pix_fmt(depth)},hwupload"]
    else:
        cmd += ["-pix_fmt", pix_fmt(depth)]
    return cmd + ["-c:v", encoder, *fam.extra, "-f", "null", "-"]


def _works(cmd: list[str]) -> bool:
    try:
        res = run_hidden(cmd, timeout=25)
    except (OSError, subprocess.SubprocessError):
        return False
    return res.returncode == 0


def _takes_10bit(caps: Capabilities, fam: HwFamily, encoder: str) -> bool:
    """Whether a 10-bit test makes sense: without p010 in the encoder's list FFmpeg would quietly convert to 8-bit."""
    if fam.key == "vaapi":
        return True  # VA-API lists only "vaapi"; the upload format decides, and the test encode tells
    fmts = caps.pix_fmts(encoder)
    return bool(fmts and "p010le" in fmts)


def _probe_family(ffmpeg: Path, caps: Capabilities, fam: HwFamily) -> tuple[dict[str, list[int]], str]:
    """Test one family's encoders one after the other (a GPU may not like parallel sessions from a single test)."""
    devices = [p for p, _n, _d in linux_render_nodes()] if fam.key == "vaapi" else [""]
    for device in devices:
        found: dict[str, list[int]] = {}
        for codec in GPU_CODECS:
            enc = fam.encoders.get(codec)
            if not enc or not caps.has_encoder(enc):
                continue
            if not _works(_test_cmd(ffmpeg, fam, enc, 8, device)):
                continue
            found[enc] = [8]
            if _takes_10bit(caps, fam, enc) and _works(_test_cmd(ffmpeg, fam, enc, 10, device)):
                found[enc].append(10)
        if found:
            return found, device
    return {}, ""


def _cache_file() -> Path:
    return data_dir() / "gpu-detect.json"


_lock = threading.Lock()


def detect(caps: Capabilities, force: bool = False) -> HwProbe:
    """Find the GPU encoders that really work (cached; ``force`` runs the tests again)."""
    with _lock:
        names, fp = gpu_fingerprint()
        key = hashlib.sha1(f"{PROBE_VERSION}\n{caps.ffmpeg}\n{caps.version}\n{fp}".encode()).hexdigest()
        if not force:
            try:
                data = json.loads(_cache_file().read_text(encoding="utf-8"))
                if data.get("key") == key:
                    probe = HwProbe.from_dict(data)
                    probe.cached = True
                    return probe
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        families = [f for f in FAMILIES if _PLATFORM in f.platforms and any(caps.has_encoder(e) for e in f.encoders.values())]
        probe = HwProbe(gpus=names)
        if families:
            with ThreadPoolExecutor(max_workers=min(4, len(families))) as pool:
                results = list(pool.map(lambda f: (f, _probe_family(caps.ffmpeg, caps, f)), families))
            for fam, (found, device) in results:
                probe.encoders.update(found)
                if found and device:
                    probe.devices[fam.key] = device
        try:
            _cache_file().write_text(json.dumps({"key": key, **probe.to_dict()}, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return probe
