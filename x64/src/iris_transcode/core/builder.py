"""Translate :class:`ConvertSettings` into FFmpeg command lines.

This module is pure (no subprocess calls) so it can be unit-tested without FFmpeg.
Pass a :class:`~iris_transcode.core.ffmpeg.Capabilities` to adapt to the local build; with
``caps=None`` every encoder/filter is assumed to exist.
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from ..i18n import tr
from . import hwaccel
from .ffmpeg import Capabilities, MediaInfo
from .hwaccel import HwChoice, RenderPolicy
from .pixfmt import resolve_pix_fmt
from .presets import (
    AUDIO_CODECS,
    CONTAINERS,
    IMAGE_FORMATS,
    RESOLUTIONS,
    SCANS,
    STANDARD_FPS,
    VIDEO_CODECS,
    AudioCodec,
    Option,
    VideoCodec,
    find_option,
    scan_choices,
    suggest_bitrate_kbps,
)
from .settings import ConvertSettings

NULL_DEVICE = "NUL" if os.name == "nt" else "/dev/null"

TWO_PASS_ENCODERS = {
    "libx264", "libx265", "libaom-av1", "libvpx", "libvpx-vp9",
    "mpeg2video", "mpeg1video", "mpeg4", "libxvid", "wmv2", "wmv1",
}
RGB_ONLY = {"qtrle", "png", "tiff", "hap"}
_SPEED_INDEX = {"fastest": 0, "fast": 1, "medium": 2, "slow": 3, "slowest": 4}
_PARAM_FLAGS = {"-x264-params", "-x265-params", "-svtav1-params"}
_FPS = {"23.976": "24000/1001", "29.97": "30000/1001", "59.94": "60000/1001"}
_FPS_DOUBLE = {"23.976": "48000/1001", "29.97": "60000/1001", "59.94": "120000/1001"}
# Encoders that only accept broadcast frame rates (MPEG-1/2 frame_rate_code); the MXF muxer has the same rule.
STANDARD_FPS_ENCODERS = {"mpeg1video", "mpeg2video"}
_SCAN_LABELS = dict(SCANS)
_AUDIO_RATES = {
    "mp3": (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000),
    "mp2": (16000, 22050, 24000, 32000, 44100, 48000),
    "ac3": (32000, 44100, 48000),
    "eac3": (32000, 44100, 48000),
    "opus": (8000, 12000, 16000, 24000, 48000),
    "he_aac": (16000, 22050, 24000, 32000, 44100, 48000),
    "truehd": (44100, 48000, 88200, 96000, 176400, 192000),
}


class BuildError(ValueError):
    """The requested combination cannot be encoded."""


@dataclass
class BuildResult:
    """FFmpeg command line(s) for one conversion plus the output path and any non-blocking warnings."""
    commands: list[list[str]]
    output: Path
    warnings: list[str] = field(default_factory=list)
    # Directory to create before running (image sequences).
    make_dir: Path | None = None
    # GPU encode: what ran it (for the queue) and the same job on the CPU, used if the GPU fails at run time.
    gpu: HwChoice | None = None
    fallback: BuildResult | None = None


# --------------------------------------------------------------------------- #
# Colour tables
# --------------------------------------------------------------------------- #

# zscale names for ffprobe names.
_ZS_TRC = {
    "bt709": "709", "smpte170m": "601", "smpte2084": "smpte2084", "arib-std-b67": "arib-std-b67",
    "iec61966-2-1": "iec61966-2-1", "bt2020-10": "2020_10", "bt2020-12": "2020_12", "linear": "linear",
}
_ZS_MATRIX = {"bt709": "709", "bt470bg": "470bg", "smpte170m": "170m", "bt2020nc": "2020_ncl", "bt2020c": "2020_cl"}
_ZS_PRIM = {
    "bt709": "709", "smpte170m": "170m", "bt470bg": "170m", "smpte240m": "240m",
    "bt2020": "2020", "smpte432": "smpte432",
}

# (zscale primaries, zscale transfer, zscale matrix, tag primaries, tag transfer, tag matrix)
_TARGETS = {
    "rec709": ("709", "709", "709", "bt709", "bt709", "bt709"),
    "rec2020": ("2020", "2020_10", "2020_ncl", "bt2020", "bt2020-10", "bt2020nc"),
    "dcip3": ("smpte432", "iec61966-2-1", "709", "smpte432", "iec61966-2-1", "bt709"),
    "srgb": ("709", "iec61966-2-1", "709", "bt709", "iec61966-2-1", "bt709"),
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _has_encoder(caps: Capabilities | None, name: str) -> bool:
    return caps is None or caps.has_encoder(name)


def _has_filter(caps: Capabilities | None, name: str) -> bool:
    return caps is None or caps.has_filter(name)


def _supported_pix(caps: Capabilities | None, encoder: str) -> set[str] | None:
    return caps.pix_fmts(encoder) if caps else None


def _merge_param_flags(args: list[str]) -> list[str]:
    """Merge repeated ``-x264-params`` style flags into one (FFmpeg keeps only the last)."""
    merged: dict[str, list[str]] = {}
    out: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in _PARAM_FLAGS and i + 1 < len(args):
            merged.setdefault(a, []).append(args[i + 1])
            i += 2
            continue
        out.append(a)
        i += 1
    for flag, values in merged.items():
        out += [flag, ":".join(values)]
    return out


def _nearest(value: int, allowed: tuple[int, ...]) -> int:
    return min(allowed, key=lambda a: (abs(a - value), -a))


def _rate(value: str) -> float:
    """Frame rate of a FRAME_RATES key or FFmpeg rational (``"25"``, ``"29.97"``, ``"30000/1001"``)."""
    value = _FPS.get(value, value)
    if "/" in value:
        num, den = value.split("/", 1)
        return float(num) / float(den)
    return float(value)


def _fps_text(rate: float) -> str:
    return f"{rate:.3f}".rstrip("0").rstrip(".").replace(".", ",") if rate % 1 else str(int(rate))


def standard_fps(src: float) -> str | None:
    """Broadcast frame rate (MXF, MPEG-1/2) to use for a source rate; ``None`` when the source already uses one.

    Rates close to a standard one (variable frame rate, 29.87…) snap to it; lower rates go to an exact multiple when
    there is one (15 → 30, 12.5 → 25, 12 → 24), otherwise to the next standard rate (20 → 24).
    """
    if src <= 0:
        return None
    if any(abs(src - rate) < 0.01 for rate, _k in STANDARD_FPS):
        return None
    for rate, key in STANDARD_FPS:
        if abs(src - rate) / rate < 0.01:
            return key
    if src < STANDARD_FPS[0][0]:
        low = [(rate, key) for rate, key in STANDARD_FPS if rate <= 30.0]
        rate, key = min(low, key=lambda rk: abs(rk[0] / src - round(rk[0] / src)))
        if abs(rate / src - round(rate / src)) < 0.01:
            return key
        return next(k for r, k in ((24.0, "24"), (25.0, "25"), (30.0, "30")) if r >= src)
    return min(STANDARD_FPS, key=lambda rk: abs(rk[0] - src))[1]


@dataclass
class ScanPlan:
    """How the scan type is handled in one conversion."""
    out: str = "progressive"  # progressive | tff | bff
    src_interlaced: bool = False
    src_tff: bool = True
    deinterlace: bool = False  # interlaced source -> progressive output

    @property
    def interlaced(self) -> bool:
        return self.out != "progressive"


def scan_plan(s: ConvertSettings, info: MediaInfo | None, codec: VideoCodec, opt: Option | None, warnings: list[str]) -> ScanPlan:
    """Resolve the requested scan type against the source and what the codec / profile can encode."""
    allowed = scan_choices(codec, opt)
    src_il = bool(info and info.interlaced)
    src_tff = bool(info and info.top_field_first) if src_il else True
    src_scan = ("tff" if src_tff else "bff") if src_il else "progressive"
    asked = s.scan if s.scan in _SCAN_LABELS and s.scan != "auto" else ""
    want = asked or src_scan
    if want not in allowed:
        fields = [a for a in allowed if a != "progressive"]
        if src_il and fields:  # keep the fields; the field order is converted if needed
            new = src_scan if src_scan in fields else fields[0]
        elif "progressive" in allowed:
            new = "progressive"
        else:
            new = allowed[0]
        if asked:
            warnings.append(tr("{c} não suporta a varredura “{a}”; usando “{b}”.", c=codec.label + (" / " + tr(opt.label) if opt else ""),
                               a=tr(_SCAN_LABELS[want]), b=tr(_SCAN_LABELS[new])))
        want = new
    plan = ScanPlan(want, src_il, src_tff)
    if want == "progressive" and src_il:
        plan.deinterlace = True
        warnings.append(tr("Origem entrelaçada: desentrelaçada (bwdif) para saída progressiva."))
    return plan


def pick_encoder(codec: VideoCodec, rate_mode: str, caps: Capabilities | None) -> str:
    """First encoder of the codec that this FFmpeg has (``None`` if none is available)."""
    available = [e for e in codec.encoders if _has_encoder(caps, e)]
    if not available:
        raise BuildError(
            (tr("{c}: nenhum codificador disponível neste FFmpeg ({e}).", c=codec.label, e=", ".join(codec.encoders)) + " " + tr(codec.note)).strip()
        )
    if rate_mode == "2pass":
        for e in available:
            if e in TWO_PASS_ENCODERS:
                return e
    return available[0]


def target_height(s: ConvertSettings, info: MediaInfo | None) -> int:
    """Output height for the chosen resolution preset (``None`` = keep the source size)."""
    for key, _label, h, fixed in RESOLUTIONS:
        if key == s.resolution:
            if fixed:
                return fixed[1]
            if h:
                return h
    if s.resolution == "custom" and s.custom_height > 0:
        return s.custom_height
    return info.height if info and info.height else 1080


def output_extension(s: ConvertSettings) -> str:
    """File extension (without dot) the settings will produce, e.g. ``mp4`` or ``png``."""
    c = CONTAINERS[s.container]
    ext = (s.extension or c.extensions[0]).lower().lstrip(".")
    return ext if ext in c.extensions else c.extensions[0]


def unique_path(path: Path) -> Path:
    """``path`` itself if free, otherwise ``name (2).ext``, ``name (3).ext``... so nothing is overwritten."""
    if not path.exists():
        return path
    n = 1
    while True:
        cand = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not cand.exists():
            return cand
        n += 1


def validate(s: ConvertSettings) -> list[str]:
    """Return a list of blocking problems with the settings (empty if OK)."""
    errors: list[str] = []
    if s.output_kind != "media":
        if s.image_format not in IMAGE_FORMATS:
            errors.append(tr("Formato de imagem desconhecido: {x}", x=s.image_format))
        return errors
    c = CONTAINERS.get(s.container)
    if not c:
        return [tr("Contêiner desconhecido: {x}", x=s.container)]
    if s.video_codec not in ("copy", "none") and s.video_codec not in VIDEO_CODECS:
        errors.append(tr("Codec de vídeo desconhecido: {x}", x=s.video_codec))
    elif s.video_codec in VIDEO_CODECS and s.video_codec not in c.video:
        errors.append(tr("{a} não é compatível com {b}.", a=VIDEO_CODECS[s.video_codec].label, b=tr(c.label)))
    if s.audio_codec not in ("copy", "none") and s.audio_codec not in AUDIO_CODECS:
        errors.append(tr("Codec de áudio desconhecido: {x}", x=s.audio_codec))
    elif s.audio_codec in AUDIO_CODECS and s.audio_codec not in c.audio:
        errors.append(tr("{a} não é compatível com {b}.", a=AUDIO_CODECS[s.audio_codec].label, b=tr(c.label)))
    if c.audio_only and s.audio_codec == "none":
        errors.append(tr("Este formato precisa de áudio."))
    if s.video_codec == "none" and s.audio_codec == "none":
        errors.append(tr("Nada para exportar: vídeo e áudio estão desativados."))
    if s.container == "aac" and output_extension(s) == "aac" and s.audio_codec == "alac":
        errors.append(tr("ALAC requer a extensão .m4a."))
    return errors


# --------------------------------------------------------------------------- #
# Video
# --------------------------------------------------------------------------- #


def _speed_args(enc: str, level: str) -> list[str]:
    i = _SPEED_INDEX.get(level, 2)
    if enc in ("libx264", "libx265"):
        return ["-preset", ["ultrafast", "veryfast", "medium", "slow", "veryslow"][i]]
    if enc == "libsvtav1":
        return ["-preset", str([12, 10, 8, 5, 2][i])]
    if enc == "libaom-av1":
        return ["-cpu-used", str([8, 6, 4, 2, 1][i]), "-row-mt", "1"]
    if enc == "libvpx-vp9":
        return ["-cpu-used", str([5, 4, 2, 1, 0][i]), "-deadline", "good", "-row-mt", "1"]
    if enc == "libvpx":
        return ["-cpu-used", str([5, 4, 2, 1, 0][i]), "-deadline", "good"]
    if enc == "libvvenc":
        return ["-preset", ["faster", "fast", "medium", "slow", "slower"][i]]
    return []


def _rate_args(enc: str, mode: str, quality: int, kbps: int) -> list[str]:
    b = f"{kbps}k"
    buf = f"{kbps * 2}k"
    cbr = ["-b:v", b, "-minrate", b, "-maxrate", b, "-bufsize", buf]
    if mode == "lossless":
        if enc == "libx264":
            return ["-crf", "0"]
        if enc == "libx265":
            return ["-x265-params", "lossless=1"]
        if enc == "libvpx-vp9":
            return ["-lossless", "1"]
        return []
    if enc == "libx264":
        return {"crf": ["-crf", str(quality)], "vbr": ["-b:v", b], "2pass": ["-b:v", b],
                "cbr": cbr + ["-x264-params", "nal-hrd=cbr"]}[mode]
    if enc == "libx265":
        return {"crf": ["-crf", str(quality)], "vbr": ["-b:v", b], "2pass": ["-b:v", b],
                "cbr": cbr + ["-x265-params", "strict-cbr=1"]}[mode]
    if enc == "libsvtav1":
        return {"crf": ["-crf", str(quality)], "vbr": ["-b:v", b],
                "cbr": ["-b:v", b, "-svtav1-params", "rc=2"]}.get(mode, ["-b:v", b])
    if enc in ("libaom-av1", "libvpx-vp9"):
        return {"crf": ["-crf", str(quality), "-b:v", "0"], "vbr": ["-b:v", b], "2pass": ["-b:v", b], "cbr": cbr}[mode]
    if enc == "libvpx":
        return {"crf": ["-crf", str(quality), "-b:v", "50M"], "vbr": ["-b:v", b], "2pass": ["-b:v", b], "cbr": cbr}[mode]
    if enc == "libvvenc":
        return ["-qp", str(quality)] if mode == "crf" else ["-b:v", b]
    if enc == "libtheora":
        return ["-q:v", str(quality)] if mode == "crf" else ["-b:v", b]
    # mpeg1/2/4, xvid, wmv, mjpeg: qscale or bitrate
    if mode == "crf":
        return ["-q:v", str(quality)]
    return cbr if mode == "cbr" else ["-b:v", b]


def _color_names(info: MediaInfo | None) -> tuple[str, str, str, str]:
    """(zscale primaries, transfer, matrix, range) describing the source."""
    hd = bool(info and info.height >= 720) or info is None
    prim = _ZS_PRIM.get(info.color_primaries if info else "", "709" if hd else "170m")
    trc = _ZS_TRC.get(info.color_transfer if info else "", "709")
    mat = _ZS_MATRIX.get(info.color_space if info else "", "709" if hd else "170m")
    if info and info.pix_fmt.startswith(("rgb", "bgr", "gbr", "argb", "abgr", "bgra")):
        mat = "rgb"
    rng = "full" if info and info.color_range == "pc" else "limited"
    return prim, trc, mat, rng


def _video_filters(
    s: ConvertSettings, info: MediaInfo | None, pix: str, opt: Option | None, codec: VideoCodec | None,
    caps: Capabilities | None, warnings: list[str], is_rgb_out: bool,
    scan: ScanPlan | None = None, standard_rate: bool = False,
) -> tuple[list[str], list[str]]:
    """Return (filter chain, colour-tag args)."""
    vf: list[str] = []
    tags: list[str] = []
    zscale = _has_filter(caps, "zscale")
    scan = scan or ScanPlan()

    # 0. deinterlace (before anything that mixes lines: tone mapping, scaling, colour conversion)
    if scan.deinterlace:
        parity = "tff" if scan.src_tff else "bff"
        deint = "bwdif" if _has_filter(caps, "bwdif") else "yadif" if _has_filter(caps, "yadif") else ""
        if deint:
            vf.append(f"{deint}=mode=send_frame:parity={parity}:deint=all")
        else:
            warnings.append(tr("Filtro de desentrelaçamento indisponível neste FFmpeg; a origem entrelaçada foi mantida como está."))

    # 1. HDR -> SDR tone mapping
    tonemapped = False
    if s.tonemap and info and info.is_hdr:
        if zscale and _has_filter(caps, "tonemap"):
            prim, trc, mat, rng = _color_names(info)
            vf += [
                f"zscale=tin={trc}:pin={prim}:min={mat}:rin={rng}:t=linear:npl=100",
                "format=gbrpf32le",
                "zscale=p=709",
                f"tonemap=tonemap={s.tonemap_algorithm}:desat=0",
            ]
            tonemapped = True
        else:
            warnings.append(tr("Tone mapping HDR→SDR requer os filtros zscale e tonemap (FFmpeg com libzimg); ignorado."))

    # 2. frame rate
    fps = (opt.fps if opt and opt.fps else None) or (s.fps if s.fps != "source" else None)
    src_fps = info.fps if info and info.fps else 0.0
    # Interlaced output from a progressive source: weave pairs of frames into fields when the source has twice the
    # frame rate (50p -> 25i, 59.94p -> 29.97i); otherwise the frames are flagged as interlaced (PsF).
    weave = False
    if scan.interlaced and not scan.src_interlaced and src_fps:
        weave = src_fps >= 2 * _rate(fps) * 0.99 if fps else src_fps >= 47
    if weave:
        if fps:
            vf.append(f"fps={_FPS_DOUBLE.get(fps) or f'{_rate(fps) * 2:g}'}")
    else:
        if not fps and standard_rate and src_fps:
            snapped = standard_fps(src_fps)
            if snapped:
                fps = snapped
                warnings.append(tr("Este formato exige taxa de quadros padrão de broadcast: {a} fps convertido para {b} fps.",
                                   a=_fps_text(src_fps), b=_fps_text(_rate(snapped))))
        if fps:
            vf.append(f"fps={_FPS.get(fps, fps)}")
    keep_fields = scan.interlaced and scan.src_interlaced
    size_start = len(vf)

    # 3. size
    fixed: tuple[int, int] | None = opt.size if opt and opt.size else None
    short_side = None
    for key, _label, h, fx in RESOLUTIONS:
        if key == s.resolution and not fixed:
            fixed, short_side = fx, h
    if s.resolution == "custom" and not (opt and opt.size):
        w, h = s.custom_width, s.custom_height
        if w > 0 and h > 0:
            fixed = (w, h)
        elif w > 0:
            vf.append(f"scale={w}:-2:flags=lanczos")
        elif h > 0:
            vf.append(f"scale=-2:{h}:flags=lanczos")
    if fixed:
        w, h = fixed
        mode = "fit" if (opt and opt.size) else s.fit_mode
        if mode == "crop":
            vf += [f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={w}:{h}"]
        elif mode == "stretch":
            vf.append(f"scale={w}:{h}:flags=lanczos")
        else:
            vf += [
                f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos",
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
                "setsar=1",
            ]
    elif short_side:
        vf.append(f"scale={short_side}:-2:flags=lanczos" if info and info.is_portrait else f"scale=-2:{short_side}:flags=lanczos")
    if codec and codec.key == "hap":
        vf.append("scale=trunc(iw/4)*4:trunc(ih/4)*4")
    if keep_fields:  # scale each field on its own so the two fields do not blend
        vf[size_start:] = [f + ":interl=1" if f.startswith("scale=") else f for f in vf[size_start:]]

    # 4. colour conversion
    want_space = s.color_space != "auto" or tonemapped
    want_range = s.color_range != "auto"
    if want_space or want_range:
        space = s.color_space if s.color_space != "auto" else "rec709"
        zp, zt, zm, tp, tt, tm = _TARGETS[space]
        if space == "rec2020" and s.bit_depth >= 12:
            zt, tt = "2020_12", "bt2020-12"
        if is_rgb_out:
            zm, tm = "rgb", "gbr"
        rng_name = {"limited": "limited", "full": "full"}.get(s.color_range, "full" if is_rgb_out else "limited")
        if zscale:
            parts: list[str] = []
            if not tonemapped:  # after tone mapping the frame properties already describe the signal
                prim, trc, mat, rin = _color_names(info)
                parts += [f"min={mat}", f"pin={prim}", f"tin={trc}", f"rin={rin}"]
            if want_space:
                parts += [f"p={zp}", f"t={zt}", f"m={zm}"]
            parts.append(f"r={rng_name}")
            vf.append("zscale=" + ":".join(parts))
        else:
            warnings.append(tr("zscale indisponível: espaço de cor apenas marcado (sem conversão); faixa via swscale."))
            vf.append(f"scale=out_range={'pc' if rng_name == 'full' else 'tv'}")
        if want_space:
            tags += ["-color_primaries", tp, "-color_trc", tt, "-colorspace", tm]
        if want_range:
            tags += ["-color_range", "pc" if rng_name == "full" else "tv"]

    # 5. scan type + pixel format
    if scan.interlaced:
        if weave:
            vf.append(f"tinterlace=mode={'interleave_top' if scan.out == 'tff' else 'interleave_bottom'}:flags=cvlpf")
        elif scan.src_interlaced and (scan.out == "tff") != scan.src_tff:
            vf.append(f"fieldorder={scan.out}")
        vf += [f"setfield={scan.out}", "scale=interl=1"]  # field-aware chroma conversion
    vf.append(f"format={pix}")
    return vf, tags


def _raw_choice(
    container_key: str, model: str, chroma: str, depth: int, alpha: bool, caps: Capabilities | None, warnings: list[str],
) -> tuple[str, str]:
    """Pick (encoder, pix_fmt) for uncompressed video using combinations that round-trip in the container."""
    def has(e: str) -> bool:
        return _has_encoder(caps, e)

    if depth == 10 and has("v210"):
        if model == "rgb":
            if alpha:
                warnings.append(tr("RGB 10-bit sem compressão não suporta alfa; ignorado."))
            return "r210", "gbrp10le"
        if chroma == "444" and has("v410"):
            return "v410", "yuv444p10le"
        if chroma != "422":
            warnings.append(tr("YUV 10-bit sem compressão é 4:2:2 (v210) ou 4:4:4 (v410); usando 4:2:2."))
        return "v210", "yuv422p10le"
    if depth >= 12:
        warnings.append(
            tr("{d}-bit sem compressão não é lido por todos os players/FFmpeg antigos; prefira FFV1, ProRes ou CineForm.", d=depth)
        )
        return "rawvideo", resolve_pix_fmt(model, chroma, depth, alpha, None)
    if depth == 10:
        depth = 8
    if model == "rgb":
        return "rawvideo", "rgba" if alpha else "rgb24"
    if alpha:
        warnings.append(tr("YUV sem compressão não suporta alfa; use RGB. Alfa ignorado."))
    if chroma != "422" and container_key == "mov":
        warnings.append(tr("QuickTime sem compressão 8-bit YUV é 4:2:2; usando 4:2:2."))
        chroma = "422"
    if container_key == "mov":
        return "rawvideo", "uyvy422"
    if chroma == "444":
        warnings.append(tr("YUV 4:4:4 8-bit sem compressão não é suportado neste contêiner; usando 4:2:2."))
        chroma = "422"
    return "rawvideo", {"420": "yuv420p", "422": "yuv422p"}[chroma] if container_key == "mkv" else "yuv422p"


_GPU_WHY = {
    "nogpu": "Nenhum codificador de GPU funcional foi detectado; usando a CPU.",
    "codec": "A GPU deste computador não codifica {c}; usando a CPU.",
    "depth": "A GPU deste computador não codifica {c} {d}-bit; usando a CPU.",
    "mode": "A GPU não faz o modo “{m}”; usando a CPU.",
    "chroma": "A GPU codifica apenas 4:2:0 sem alfa; usando a CPU para manter {x}.",
    "interlaced": "Saída entrelaçada é codificada na CPU.",
}
_MODE_LABELS = {"2pass": "2 passagens", "lossless": "sem perdas"}


def gpu_choice(
    s: ConvertSettings, render: RenderPolicy | None, codec: VideoCodec, mode: str, chroma: str, depth: int,
    model: str, alpha: bool, interlaced: bool, warnings: list[str],
) -> HwChoice | None:
    """GPU encoder for this encode, or ``None`` for the CPU.

    The GPU is used only when it produces exactly what was asked (4:2:0, no alpha, progressive, a bit depth the
    GPU really encodes, constant quality or bitrate): it never silently lowers the output. In “GPU” mode the reason
    for falling back to the CPU is reported as a warning.
    """
    if render is None or render.mode == "cpu" or codec.key not in hwaccel.GPU_CODECS:
        return None
    why, extra = "", {}
    if mode not in ("crf", "vbr", "cbr"):
        why, extra = "mode", {"m": tr(_MODE_LABELS.get(mode, mode))}
    elif chroma != "420" or model != "yuv" or alpha:
        why, extra = "chroma", {"x": "alfa" if alpha else "RGB" if model != "yuv" else f"{chroma[0]}:{chroma[1]}:{chroma[2]}"}
    elif interlaced:
        why = "interlaced"
    else:
        choice, why = render.choose(codec.key, depth, s.speed)
        if choice:
            return choice
    if why and render.mode == "gpu":
        warnings.append(tr(_GPU_WHY[why], c=codec.label, d=depth, **extra))
    return None


def _video_args(
    s: ConvertSettings, info: MediaInfo | None, caps: Capabilities | None, container_key: str,
    ext: str, warnings: list[str], render: RenderPolicy | None = None, pre: list[str] | None = None,
) -> tuple[list[str], list[str], str | None]:
    """Return (args for pass 2 / single pass, extra args for pass 1 only, encoder name).

    With a :class:`RenderPolicy` the video may go to a GPU encoder; its global options (VA-API device) are
    appended to ``pre``, to be placed before ``-i``.
    """
    if s.video_codec == "none":
        return ["-vn"], [], None
    if s.video_codec == "copy":
        return ["-c:v", "copy"], [], None

    codec = VIDEO_CODECS[s.video_codec]
    opt = find_option(codec.profiles, s.video_profile or codec.default_profile) if codec.profiles else None

    mode = s.rate_mode if s.rate_mode in codec.rate_modes else (codec.rate_modes[0] if codec.rate_modes else "")
    enc = pick_encoder(codec, mode, caps)
    if mode == "2pass" and enc not in TWO_PASS_ENCODERS:
        warnings.append(tr("{e} não suporta 2-pass; usando VBR.", e=enc))
        mode = "vbr"

    chromas = (opt.chromas if opt and opt.chromas else None) or codec.chromas
    depths = (opt.depths if opt and opt.depths else None) or codec.depths
    chroma = s.chroma if s.chroma in chromas else chromas[0]
    depth = s.bit_depth if s.bit_depth in depths else _nearest(s.bit_depth, depths)
    alpha_ok = codec.alpha and (opt.alpha is not False if opt and opt.alpha is not None else True)
    if s.alpha and not alpha_ok:
        warnings.append(tr("{c} não suporta canal alfa; ignorado.", c=codec.label + (" / " + tr(opt.label) if opt else "")))
    use_alpha = s.alpha and alpha_ok
    if codec.key == "hap" and opt:
        use_alpha = opt.value == "hap_alpha"
    model = "rgb" if codec.key in RGB_ONLY else (s.color_model if codec.rgb else "yuv")
    if codec.key == "cineform" and use_alpha:
        model = "rgb"
    if use_alpha and model == "yuv":
        chroma = "444" if "444" in chromas else chroma

    scan = scan_plan(s, info, codec, opt, warnings)
    gpu = gpu_choice(s, render, codec, mode, chroma, depth, model, use_alpha, scan.interlaced, warnings)
    if gpu:
        enc, pix = gpu.encoder, hwaccel.pix_fmt(depth)
        if pre is not None:
            pre += hwaccel.pre_input_args(gpu)
    elif codec.key == "uncompressed":
        enc, pix = _raw_choice(container_key, model, chroma, depth, use_alpha, caps, warnings)
    elif opt and opt.pix_fmt:
        pix = opt.pix_fmt
    elif codec.fixed_pix:
        pix = codec.fixed_pix[1 if use_alpha else 0]
    else:
        pix = resolve_pix_fmt(model, chroma, depth, use_alpha, _supported_pix(caps, enc))
    is_rgb = not pix.startswith(("yuv", "ya", "nv12", "p010"))

    standard_rate = container_key == "mxf" or enc in STANDARD_FPS_ENCODERS
    vf, tags = _video_filters(s, info, pix, opt, codec, caps, warnings, is_rgb, scan, standard_rate)
    if gpu:
        vf += hwaccel.filter_tail(gpu)
    args: list[str] = ["-c:v", enc]
    if opt:
        args += list(opt.args)
    if scan.interlaced:
        top = scan.out == "tff"
        if enc == "libx264":
            args += ["-flags", "+ilme+ildct", "-x264-params", "tff=1" if top else "bff=1"]
        elif enc == "mpeg2video":
            args += ["-flags", "+ilme+ildct", "-alternate_scan", "1"]
        elif enc in ("prores_ks", "dvvideo", "dnxhd"):
            args += ["-flags", "+ildct"]
        args += ["-field_order:v", "tt" if top else "bb"]
    elif scan.deinterlace:
        args += ["-field_order:v", "progressive"]
    if codec.key == "prores":
        args += ["-vendor", "apl0"]
    if codec.key == "dv":
        args += ["-chroma_sample_location", "topleft"]
    if enc == "rawvideo" and container_key == "mkv":
        args += ["-allow_raw_vfw", "1"]
    if codec.key == "ffv1":
        args += ["-level", "3", "-coder", "1", "-context", "1", "-g", "1", "-slicecrc", "1"]

    if mode:
        quality = s.quality if s.quality >= 0 else (codec.quality.default if codec.quality else 20)
        if codec.quality:
            quality = max(codec.quality.minimum, min(codec.quality.maximum, quality))
        explicit_br = s.bitrate_kbps > 0
        profile_sets_rate = bool(opt and "-b:v" in opt.args)
        if gpu:
            kbps = s.bitrate_kbps if explicit_br else suggest_bitrate_kbps(codec.key, target_height(s, info), info.fps if info and info.fps else 30)
            args += [*gpu.family.extra, *hwaccel.rate_args(gpu, mode, quality, kbps), *hwaccel.speed_args(gpu, s.speed)]
        elif mode in ("vbr", "cbr", "2pass") and not (profile_sets_rate and not explicit_br):
            kbps = s.bitrate_kbps if explicit_br else suggest_bitrate_kbps(codec.key, target_height(s, info), info.fps if info and info.fps else 30)
            args += _rate_args(enc, mode, quality, kbps)
        elif mode in ("crf", "lossless"):
            args += _rate_args(enc, mode, quality, 0)
        if codec.speed and not gpu:
            args += _speed_args(enc, s.speed)

    if codec.key == "hevc" and container_key in ("mp4", "mov"):
        args += ["-tag:v", "hvc1"]
    if enc in ("libvpx", "libvpx-vp9") and use_alpha:
        args += ["-auto-alt-ref", "0"]
    if enc == "libxvid" or (enc == "mpeg4" and codec.key == "xvid"):
        if container_key not in ("avi", "mkv"):
            args = _strip_flag(args, "-vtag")
    if codec.key == "mpeg2" and chroma == "422" and not (opt and opt.args):
        args += ["-profile:v", "0"]

    args += ["-vf", ",".join(vf)] if vf else []
    args += tags
    args = _merge_param_flags(args)

    pass1_extra: list[str] = []
    if mode == "2pass":
        # ":v" keeps the pass options off the audio encoder (FFmpeg 7+ applies them to every stream)
        pass1_extra = ["-pass:v", "1"]
        args += ["-pass:v", "2"]
    return args, pass1_extra, enc


def _strip_flag(args: list[str], flag: str) -> list[str]:
    out: list[str] = []
    skip = False
    for a in args:
        if skip:
            skip = False
        elif a == flag:
            skip = True
        else:
            out.append(a)
    return out


# --------------------------------------------------------------------------- #
# Audio
# --------------------------------------------------------------------------- #


def _audio_args(s: ConvertSettings, caps: Capabilities | None, container_key: str, warnings: list[str]) -> list[str]:
    if s.audio_codec == "none":
        return ["-an"]
    if s.audio_codec == "copy":
        return ["-c:a", "copy"]
    codec: AudioCodec = AUDIO_CODECS[s.audio_codec]
    enc = next((e for e in codec.encoders if _has_encoder(caps, e)), None)
    if enc is None:
        raise BuildError((tr("{c}: codificador indisponível neste FFmpeg.", c=codec.label) + " " + tr(codec.note)).strip())
    if codec.key.startswith("pcm_") and container_key == "aiff":
        enc = enc.replace("le", "be")
    args = ["-c:a", enc]
    kbps = s.audio_bitrate_kbps or codec.default_bitrate
    if codec.bitrates:
        args += ["-b:a", f"{kbps}k"]
    if codec.key == "he_aac":
        args += ["-profile:a", "aac_he"]
    elif codec.key == "flac":
        args += ["-compression_level", "8"]
    elif codec.key == "opus":
        args += ["-vbr", "on"]
    elif codec.key == "truehd":
        args += ["-strict", "-2"]
    if codec.key in ("flac", "opus") and container_key == "mp4":
        args += ["-strict", "-2"]

    rate = CONTAINERS[container_key].force_sample_rate or (int(s.sample_rate) if s.sample_rate != "source" else 0)
    allowed = _AUDIO_RATES.get(codec.key)
    if rate and allowed and rate not in allowed:
        new = _nearest(rate, allowed)
        warnings.append(tr("{c} não suporta {r} Hz; usando {n} Hz.", c=codec.label, r=rate, n=new))
        rate = new
    if rate:
        args += ["-ar", str(rate)]
    forced_ch = CONTAINERS[container_key].force_channels
    if forced_ch:
        args += ["-ac", str(forced_ch)]
    elif s.channels != "source":
        ch = int(s.channels)
        if codec.key == "ac3" and ch > 6:
            ch = 6
            warnings.append(tr("AC3 suporta no máximo 5.1; canais reduzidos."))
        args += ["-ac", str(ch)]
    return args


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #


def _base_cmd(ffmpeg: str, src: Path, s: ConvertSettings, pre: list[str] | None = None) -> list[str]:
    cmd = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-progress", "pipe:1", "-nostats", *(pre or [])]
    start, end = s.trim_start.strip(), s.trim_end.strip()
    if start:
        cmd += ["-ss", start]
    if end:
        t0, t1 = parse_time(start) or 0.0, parse_time(end)
        cmd += ["-t", f"{max(t1 - t0, 0.0):.3f}"] if t1 is not None else ["-to", end]
    return cmd + ["-i", str(src)]


def effective_duration(s: ConvertSettings, info: MediaInfo | None) -> float:
    """Output duration in seconds (for progress), honouring trim settings."""
    if not info or not info.duration:
        return 0.0
    start = parse_time(s.trim_start) or 0.0
    end = parse_time(s.trim_end) or info.duration
    return max(0.0, min(end, info.duration) - start)


def parse_time(text: str) -> float | None:
    """Parse ``HH:MM:SS(.ms)``, ``MM:SS`` or plain seconds into seconds (``None`` if empty/invalid)."""
    text = text.strip()
    if not text:
        return None
    try:
        total = 0.0
        for part in text.split(":"):
            total = total * 60 + float(part)
        return total
    except ValueError:
        return None


def build_convert(
    src: Path, out_dir: Path, s: ConvertSettings, info: MediaInfo | None = None,
    caps: Capabilities | None = None, ffmpeg: str = "ffmpeg", passlog: str | None = None,
    render: RenderPolicy | None = None,
) -> BuildResult:
    """Translate :class:`ConvertSettings` into FFmpeg command(s) for ``src`` → ``out_dir``.

    ``render`` (GPU / CPU / automatic, from Settings) may send the video to a GPU encoder; ``None`` = CPU.
    Raises :class:`BuildError` when the combination cannot be encoded with this FFmpeg.
    """
    errors = validate(s)
    if errors:
        raise BuildError(" ".join(errors))
    if s.output_kind == "media":
        return _build_media(src, out_dir, s, info, caps, ffmpeg, passlog, render)
    return _build_image(src, out_dir, s, info, caps, ffmpeg)


def _build_media(src, out_dir, s, info, caps, ffmpeg, passlog, render=None, dst=None) -> BuildResult:
    c = CONTAINERS[s.container]
    ext = output_extension(s)
    if dst is None:
        dst = unique_path(out_dir / f"{src.stem}.{ext}")
        if dst.resolve() == src.resolve():
            dst = unique_path(out_dir / f"{src.stem}_converted.{ext}")
    warnings: list[str] = []
    pre: list[str] = []

    vargs, pass1_extra, enc = _video_args(s, info, caps, c.key, ext, warnings, render, pre)
    gpu = hwaccel.family_of(enc or "")
    aargs = _audio_args(s, caps, c.key, warnings)

    maps: list[str] = []
    if s.video_codec != "none":
        maps += ["-map", "0:v:0?"]
    if s.audio_codec != "none":
        maps += ["-map", "0:a?" if s.all_audio_tracks else "0:a:0?"]

    tail: list[str] = ["-sn", "-dn", "-map_metadata", "0"]
    muxer = c.muxer_for(ext)
    if muxer:
        tail += ["-f", muxer]
    if muxer in ("mp4", "mov", "ipod"):
        tail += ["-movflags", "+faststart"]
    if ext == "m2ts":
        tail += ["-mpegts_m2ts_mode", "1"]
    extra = shlex.split(s.extra_args, posix=False) if s.extra_args.strip() else []

    base = _base_cmd(ffmpeg, src, s, pre)
    if gpu:
        result = BuildResult([base + maps + vargs + aargs + tail + extra + [str(dst)]], dst, warnings)
        result.gpu = HwChoice(gpu, s.video_codec, enc, render.probe.devices.get(gpu.key, "") if render and render.probe else "")
        result.fallback = _build_media(src, out_dir, s, info, caps, ffmpeg, passlog, None, dst)
        return result
    if pass1_extra:
        log = passlog or str(out_dir / f".iris-transcode_{src.stem}")
        first = base + maps + _swap_pass(vargs, 1) + ["-passlogfile:v", log, "-an", "-f", "null", NULL_DEVICE]
        second = base + maps + vargs + aargs + ["-passlogfile:v", log] + tail + extra + [str(dst)]
        return BuildResult([first, second], dst, warnings)
    return BuildResult([base + maps + vargs + aargs + tail + extra + [str(dst)]], dst, warnings)


def _swap_pass(args: list[str], n: int) -> list[str]:
    out = list(args)
    for i, a in enumerate(out[:-1]):
        if a in ("-pass", "-pass:v"):
            out[i + 1] = str(n)
    return out


# --- images ---------------------------------------------------------------- #


def _build_image(src, out_dir, s, info, caps, ffmpeg) -> BuildResult:
    fmt = IMAGE_FORMATS[s.image_format]
    warnings: list[str] = []
    if not _has_encoder(caps, fmt.encoder):
        raise BuildError(tr("{f}: codificador '{e}' indisponível neste FFmpeg.", f=tr(fmt.label), e=fmt.encoder))
    alpha = s.image_alpha and fmt.alpha
    if s.image_alpha and not fmt.alpha:
        warnings.append(tr("{f} não suporta alfa; ignorado.", f=tr(fmt.label)))
    depth = s.image_depth if s.image_depth in fmt.depths else _nearest(s.image_depth, fmt.depths)
    q = s.image_quality if s.image_quality >= 0 else (fmt.quality.default if fmt.quality else 0)
    sup = _supported_pix(caps, fmt.encoder)

    args = ["-c:v", fmt.encoder]
    if fmt.key == "jpg":
        pix = "yuvj420p" if not sup or "yuvj420p" in sup else resolve_pix_fmt("yuv", "420", 8, False, sup)
        args += ["-q:v", str(round(31 - (q / 100) * 29))]
        alpha = False
    elif fmt.key == "png":
        pix = resolve_pix_fmt("rgb", "444", depth, alpha, sup)
        args += ["-compression_level", str(q)]
    elif fmt.key == "jxl":
        pix = resolve_pix_fmt("rgb", "444", depth, alpha, sup)
        args += ["-distance", "0" if q >= 100 else f"{(100 - q) / 10:.2f}"]
    elif fmt.key == "webp":
        pix = resolve_pix_fmt("yuv", "420", 8, alpha, sup)
        args += ["-quality", str(q)]
        if q >= 100:
            args += ["-lossless", "1"]
    elif fmt.key == "tiff":
        pix = resolve_pix_fmt("rgb", "444", depth, alpha, sup)
        args += ["-compression_algo", s.image_compression or "lzw"]
    elif fmt.key == "exr":
        pix = resolve_pix_fmt("rgb", "444", 32, alpha, sup)
        args += ["-format", "half" if depth == 16 else "float", "-compression", s.image_compression or "zip16"]
    elif fmt.key == "dpx":
        pix = resolve_pix_fmt("rgb", "444", depth, alpha, sup)
    else:  # bmp, tga
        pix = resolve_pix_fmt("rgb", "444", 8, alpha, sup)

    probe_copy = s.copy(video_codec="none", fps="source" if s.output_kind == "image" else s.image_fps)
    vf, tags = _video_filters(probe_copy, info, pix, None, None, caps, warnings, True)
    base = _base_cmd(ffmpeg, src, s) + ["-map", "0:v:0", "-an", "-sn", "-dn"] + args
    base += ["-vf", ",".join(vf)] + tags

    if s.output_kind == "image":
        dst = unique_path(out_dir / f"{src.stem}.{fmt.extension}")
        return BuildResult([base + ["-frames:v", "1", "-update", "1", str(dst)]], dst, warnings)

    folder = out_dir / f"{src.stem}_{fmt.key}"
    n = 1
    while folder.exists():
        folder = out_dir / f"{src.stem}_{fmt.key} ({n})"
        n += 1
    pattern = folder / f"{src.stem}_%06d.{fmt.extension}"
    cmd = base + ["-start_number", str(s.image_start_number), "-fps_mode", "passthrough" if s.image_fps == "source" else "cfr", str(pattern)]
    return BuildResult([cmd], folder, warnings, make_dir=folder)
