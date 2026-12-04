"""Static catalogue of containers, codecs and options Iris Transcode can target.

Everything here is plain data (no FFmpeg calls). Whether a given encoder is
actually usable depends on the FFmpeg build; see :mod:`iris_transcode.core.ffmpeg`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Option:
    """A selectable value. ``args`` / ``pix_fmt`` / ``size`` are applied when chosen."""

    value: str
    label: str
    args: tuple[str, ...] = ()
    pix_fmt: str | None = None
    size: tuple[int, int] | None = None
    fps: str | None = None
    # Optional restrictions that override the codec defaults for this option.
    chromas: tuple[str, ...] | None = None
    depths: tuple[int, ...] | None = None
    alpha: bool | None = None
    # Scan types this profile allows ("progressive", "tff", "bff"); None: whatever the codec allows.
    scans: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Quality:
    """A quality scale (CRF/CQ/qscale...) of a codec: range, default and whether lower is better."""
    label: str
    minimum: int
    maximum: int
    default: int
    # Whether a *lower* number means better quality (CRF/QP/qscale) or higher (WebP, JPEG %).
    lower_is_better: bool = True


# --------------------------------------------------------------------------- #
# Generic choices
# --------------------------------------------------------------------------- #

# Speed is expressed on a common 5-step scale and mapped per encoder in the builder.
SPEEDS: tuple[Option, ...] = (
    Option("fastest", "Mais rápido"),
    Option("fast", "Rápido"),
    Option("medium", "Equilibrado"),
    Option("slow", "Lento (melhor compressão)"),
    Option("slowest", "Muito lento (máxima compressão)"),
)

RATE_MODES: dict[str, str] = {
    "crf": "Qualidade constante (CRF/CQ)",
    "vbr": "VBR (taxa variável)",
    "cbr": "CBR (taxa constante)",
    "2pass": "2-Pass (2 passagens)",
    "lossless": "Sem perdas",
}

CHROMAS: dict[str, str] = {
    "420": "4:2:0",
    "422": "4:2:2",
    "444": "4:4:4",
}

DEPTH_LABELS: dict[int, str] = {8: "8-bit", 10: "10-bit", 12: "12-bit", 16: "16-bit", 32: "32-bit float"}

# (key, label, height of the *short* side, fixed (w, h) or None)
RESOLUTIONS: tuple[tuple[str, str, int | None, tuple[int, int] | None], ...] = (
    ("source", "Original", None, None),
    ("144p", "144p (256×144)", 144, None),
    ("240p", "240p (426×240)", 240, None),
    ("360p", "360p (640×360)", 360, None),
    ("480p", "480p SD (854×480)", 480, None),
    ("576p", "576p PAL (1024×576)", 576, None),
    ("720p", "720p HD (1280×720)", 720, None),
    ("1080p", "1080p Full HD (1920×1080)", 1080, None),
    ("1440p", "1440p QHD (2560×1440)", 1440, None),
    ("2160p", "2160p 4K UHD (3840×2160)", 2160, None),
    ("4320p", "4320p 8K UHD (7680×4320)", 4320, None),
    ("dci2k", "DCI 2K (2048×1080)", None, (2048, 1080)),
    ("dci4k", "DCI 4K (4096×2160)", None, (4096, 2160)),
    ("dci8k", "DCI 8K (8192×4320)", None, (8192, 4320)),
    ("custom", "Personalizada…", None, None),
)

FRAME_RATES: tuple[tuple[str, str], ...] = (
    ("source", "Original"),
    ("23.976", "23,976"),
    ("24", "24"),
    ("25", "25"),
    ("29.97", "29,97"),
    ("30", "30"),
    ("48", "48"),
    ("50", "50"),
    ("59.94", "59,94"),
    ("60", "60"),
    ("120", "120"),
)

# Scan type of the output. "auto" keeps the source's scan when the codec can encode it.
SCANS: tuple[tuple[str, str], ...] = (
    ("auto", "Automático (manter a da origem)"),
    ("progressive", "Progressiva"),
    ("tff", "Entrelaçada — campo superior primeiro (TFF)"),
    ("bff", "Entrelaçada — campo inferior primeiro (BFF)"),
)

# Frame rates that broadcast formats accept (MXF, MPEG-1/2 video): (rate, key used in FRAME_RATES).
STANDARD_FPS: tuple[tuple[float, str], ...] = (
    (24000 / 1001, "23.976"), (24.0, "24"), (25.0, "25"), (30000 / 1001, "29.97"), (30.0, "30"),
    (48.0, "48"), (50.0, "50"), (60000 / 1001, "59.94"), (60.0, "60"), (120.0, "120"),
)

COLOR_SPACES: tuple[tuple[str, str], ...] = (
    ("auto", "Automático (manter origem)"),
    ("rec709", "Rec.709"),
    ("rec2020", "Rec.2020"),
    ("dcip3", "DCI-P3"),
    ("srgb", "sRGB"),
)

COLOR_RANGES: tuple[tuple[str, str], ...] = (
    ("auto", "Automático"),
    ("limited", "Limited (16–235)"),
    ("full", "Full (0–255)"),
)

TONEMAPS: tuple[tuple[str, str], ...] = (
    ("hable", "Hable (filmico)"),
    ("mobius", "Mobius"),
    ("reinhard", "Reinhard"),
    ("linear", "Linear"),
    ("clip", "Clip"),
)

SAMPLE_RATES: tuple[tuple[str, str], ...] = (
    ("source", "Original"),
    ("22050", "22,05 kHz"),
    ("32000", "32 kHz"),
    ("44100", "44,1 kHz"),
    ("48000", "48 kHz"),
    ("88200", "88,2 kHz"),
    ("96000", "96 kHz"),
    ("192000", "192 kHz"),
)

CHANNELS: tuple[tuple[str, str], ...] = (
    ("source", "Original"),
    ("1", "Mono"),
    ("2", "Estéreo"),
    ("6", "5.1"),
    ("8", "7.1"),
)

AUDIO_BITRATES: tuple[int, ...] = (64, 96, 128, 160, 192, 256, 320, 384, 448, 512, 640)


# --------------------------------------------------------------------------- #
# Video codecs
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class VideoCodec:
    """A video codec the app can target: encoders, profiles, chroma/bit depths, rate modes."""
    key: str
    label: str
    encoders: tuple[str, ...]  # first one available in FFmpeg wins
    rate_modes: tuple[str, ...] = ()  # empty: quality is fixed by the profile
    chromas: tuple[str, ...] = ("420",)
    depths: tuple[int, ...] = (8,)
    alpha: bool = False
    rgb: bool = False  # RGB color model selectable
    profiles: tuple[Option, ...] = ()
    default_profile: str = ""
    quality: Quality | None = None
    speed: bool = False
    # Explicit (opaque, alpha) pixel formats when the generic resolver is not enough.
    fixed_pix: tuple[str, str] | None = None
    note: str = ""
    # Interlaced output: "native" = the encoder codes fields (TFF/BFF); "preserve" = lossless codec that keeps the
    # fields untouched (only the field order is signalled); "" = progressive only.
    interlace: str = ""


_P_PRORES = (
    Option("proxy", "Proxy", ("-profile:v", "0"), chromas=("422",), depths=(10,), alpha=False),
    Option("lt", "LT", ("-profile:v", "1"), chromas=("422",), depths=(10,), alpha=False),
    Option("standard", "422", ("-profile:v", "2"), chromas=("422",), depths=(10,), alpha=False),
    Option("hq", "422 HQ", ("-profile:v", "3"), chromas=("422",), depths=(10,), alpha=False),
    Option("4444", "4444", ("-profile:v", "4"), chromas=("444",), depths=(10,), alpha=True),
    Option("4444xq", "4444 XQ", ("-profile:v", "5"), chromas=("444",), depths=(10,), alpha=True),
)

_P_DNXHR = (
    Option("dnxhr_lb", "DNxHR LB", ("-profile:v", "dnxhr_lb"), chromas=("422",), depths=(8,)),
    Option("dnxhr_sq", "DNxHR SQ", ("-profile:v", "dnxhr_sq"), chromas=("422",), depths=(8,)),
    Option("dnxhr_hq", "DNxHR HQ", ("-profile:v", "dnxhr_hq"), chromas=("422",), depths=(8,)),
    Option("dnxhr_hqx", "DNxHR HQX (10-bit)", ("-profile:v", "dnxhr_hqx"), chromas=("422",), depths=(10,)),
    Option("dnxhr_444", "DNxHR 444 (10-bit)", ("-profile:v", "dnxhr_444"), chromas=("444",), depths=(10,)),
)

_P_CINEFORM = tuple(
    Option(v, label, ("-quality", v))
    for v, label in (
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("film1", "Film Scan 1"),
        ("film2", "Film Scan 2"),
        ("film3", "Film Scan 3"),
    )
)

_P_XDCAM = (
    Option(
        "hd422_50",
        "XDCAM HD422 50 Mbps (1080)",
        (
            "-profile:v", "0", "-level:v", "2", "-b:v", "50000k", "-minrate", "50000k",
            "-maxrate", "50000k", "-bufsize", "17825792", "-g", "12", "-bf", "2",
            "-intra_vlc", "1", "-non_linear_quant", "1", "-dc", "10", "-qmax", "5",
        ),
        pix_fmt="yuv422p",
        size=(1920, 1080),
        scans=("progressive", "tff"),
    ),
    Option(
        "hd35",
        "XDCAM HD 35 Mbps (1080)",
        (
            "-profile:v", "4", "-level:v", "4", "-b:v", "35000k", "-maxrate", "35000k",
            "-bufsize", "9781248", "-g", "12", "-bf", "2",
        ),
        pix_fmt="yuv420p",
        size=(1920, 1080),
        scans=("progressive", "tff"),
    ),
    Option(
        "hd422_50_720",
        "XDCAM HD422 50 Mbps (720)",
        (
            "-profile:v", "0", "-level:v", "4", "-b:v", "50000k", "-minrate", "50000k",
            "-maxrate", "50000k", "-bufsize", "17825792", "-g", "12", "-bf", "2",
        ),
        pix_fmt="yuv422p",
        size=(1280, 720),
        scans=("progressive",),
    ),
)

_P_XAVC = (
    Option(
        "xavc_intra_100", "XAVC Intra 100 Mbps (4:2:2 10-bit)",
        ("-profile:v", "high422", "-g", "1", "-b:v", "100000k", "-maxrate", "100000k", "-bufsize", "100000k"),
        pix_fmt="yuv422p10le", scans=("progressive", "tff"),
    ),
    Option(
        "xavc_intra_300", "XAVC Intra 300 Mbps (4:2:2 10-bit)",
        ("-profile:v", "high422", "-g", "1", "-b:v", "300000k", "-maxrate", "300000k", "-bufsize", "300000k"),
        pix_fmt="yuv422p10le", scans=("progressive", "tff"),
    ),
    Option(
        "xavc_lgop_50", "XAVC Long GOP 50 Mbps (4:2:2 10-bit)",
        ("-profile:v", "high422", "-g", "15", "-bf", "2", "-b:v", "50000k", "-maxrate", "50000k", "-bufsize", "50000k"),
        pix_fmt="yuv422p10le", scans=("progressive", "tff"),
    ),
    Option(
        "xavc_lgop_100", "XAVC Long GOP 100 Mbps (4:2:2 10-bit)",
        ("-profile:v", "high422", "-g", "30", "-bf", "2", "-b:v", "100000k", "-maxrate", "100000k", "-bufsize", "100000k"),
        pix_fmt="yuv422p10le", scans=("progressive", "tff"),
    ),
)

_P_AVCI = (
    Option(
        "avci100", "AVC-Intra 100 (1080, 4:2:2 10-bit)",
        ("-x264-params", "avcintra-class=100:colorprim=bt709:transfer=bt709:colormatrix=bt709"),
        pix_fmt="yuv422p10le", size=(1920, 1080), scans=("progressive", "tff"),
    ),
    Option(
        "avci50", "AVC-Intra 50 (1080, 4:2:0 10-bit)",
        ("-x264-params", "avcintra-class=50:colorprim=bt709:transfer=bt709:colormatrix=bt709"),
        pix_fmt="yuv420p10le", size=(1440, 1080), scans=("progressive", "tff"),
    ),
)

_P_HAP = (
    Option("hap", "HAP", ("-format", "hap"), alpha=False),
    Option("hap_alpha", "HAP Alpha", ("-format", "hap_alpha"), alpha=True),
    Option("hap_q", "HAP Q", ("-format", "hap_q"), alpha=False),
)

_P_DV = (
    Option("dv25_pal", "DV25 PAL (720×576 4:2:0)", pix_fmt="yuv420p", size=(720, 576), fps="25", scans=("progressive", "bff")),
    Option("dv25_ntsc", "DV25 NTSC (720×480 4:1:1)", pix_fmt="yuv411p", size=(720, 480), fps="29.97", scans=("progressive", "bff")),
    Option("dvcpro25_pal", "DVCPRO 25 PAL (4:1:1)", pix_fmt="yuv411p", size=(720, 576), fps="25", scans=("progressive", "bff")),
    Option("dvcpro50_pal", "DVCPRO50 PAL (4:2:2)", pix_fmt="yuv422p", size=(720, 576), fps="25", scans=("progressive", "bff")),
    Option("dvcpro50_ntsc", "DVCPRO50 NTSC (4:2:2)", pix_fmt="yuv422p", size=(720, 480), fps="29.97", scans=("progressive", "bff")),
    Option("dvcpro_hd_1080i50", "DVCPRO HD 1080i50 (1440×1080)", pix_fmt="yuv422p", size=(1440, 1080), fps="25", scans=("tff",)),
    Option("dvcpro_hd_720p50", "DVCPRO HD 720p50 (960×720)", pix_fmt="yuv422p", size=(960, 720), fps="50", scans=("progressive",)),
    Option("dvcpro_hd_720p60", "DVCPRO HD 720p59.94 (960×720)", pix_fmt="yuv422p", size=(960, 720), fps="59.94", scans=("progressive",)),
)

_P_XVID = (
    Option("xvid", "Xvid", ("-vtag", "XVID")),
    Option("divx", "DivX", ("-vtag", "DIVX")),
)

_P_WMV = (
    Option("wmv2", "WMV 8 (WMV2)"),
    Option("wmv1", "WMV 7 (WMV1)"),
)

VIDEO_CODECS: dict[str, VideoCodec] = {
    c.key: c
    for c in (
        VideoCodec(
            "h264", "H.264 / AVC", ("libx264",),
            ("crf", "vbr", "cbr", "2pass", "lossless"), ("420", "422", "444"), (8, 10),
            quality=Quality("CRF", 0, 51, 20), speed=True, interlace="native",
        ),
        VideoCodec(
            "hevc", "H.265 / HEVC", ("libx265",),
            ("crf", "vbr", "cbr", "2pass", "lossless"), ("420", "422", "444"), (8, 10, 12),
            quality=Quality("CRF", 0, 51, 24), speed=True,
        ),
        VideoCodec(
            "vvc", "H.266 / VVC", ("libvvenc",),
            ("crf", "vbr"), ("420",), (8, 10),
            quality=Quality("QP", 0, 63, 32), speed=True,
            note="Requer FFmpeg compilado com libvvenc.",
        ),
        VideoCodec(
            "av1", "AV1", ("libsvtav1", "libaom-av1"),
            ("crf", "vbr", "cbr", "2pass"), ("420",), (8, 10),
            quality=Quality("CRF", 0, 63, 30), speed=True,
        ),
        VideoCodec(
            "vp9", "VP9", ("libvpx-vp9",),
            ("crf", "vbr", "cbr", "2pass", "lossless"), ("420", "422", "444"), (8, 10, 12),
            alpha=True, quality=Quality("CRF", 0, 63, 31), speed=True, fixed_pix=("yuv420p", "yuva420p"),
            note="Canal alfa: somente 4:2:0 8-bit em WebM/MKV.",
        ),
        VideoCodec(
            "vp8", "VP8", ("libvpx",),
            ("crf", "vbr", "cbr", "2pass"), ("420",), (8,),
            alpha=True, quality=Quality("CRF", 4, 63, 10), speed=True, fixed_pix=("yuv420p", "yuva420p"),
        ),
        VideoCodec(
            "prores", "Apple ProRes", ("prores_ks",),
            (), ("422", "444"), (10,), alpha=True,
            profiles=_P_PRORES, default_profile="hq", interlace="native",
        ),
        VideoCodec(
            "dnxhr", "Avid DNxHD / DNxHR", ("dnxhd",),
            (), ("422", "444"), (8, 10),
            profiles=_P_DNXHR, default_profile="dnxhr_hq",
            note="Os perfis DNxHR não suportam vídeo entrelaçado (limitação do formato); para 1080i use ProRes, XDCAM ou AVC-Intra.",
        ),
        VideoCodec(
            "cineform", "GoPro CineForm", ("cfhd",),
            (), ("422", "444"), (10, 12), alpha=True, rgb=True,
            profiles=_P_CINEFORM, default_profile="high",
            note="Alfa e RGB usam 12-bit.",
        ),
        VideoCodec(
            "xdcam", "XDCAM HD422 / XDCAM HD 35", ("mpeg2video",),
            (), ("420", "422"), (8,), profiles=_P_XDCAM, default_profile="hd422_50", interlace="native",
        ),
        VideoCodec(
            "xavc", "XAVC / XAVC Long GOP", ("libx264",),
            ("cbr", "vbr"), ("422",), (10,), profiles=_P_XAVC, default_profile="xavc_lgop_50", interlace="native",
            note="Aproximação dos perfis Sony via libx264.",
        ),
        VideoCodec(
            "avcintra", "AVC-Intra 100", ("libx264",),
            (), ("420", "422"), (10,), profiles=_P_AVCI, default_profile="avci100", interlace="native",
        ),
        VideoCodec(
            "hap", "HAP / HAP Q / HAP Alpha", ("hap",),
            (), ("444",), (8,), alpha=True, rgb=True, profiles=_P_HAP, default_profile="hap",
            note="Requer FFmpeg com suporte a HAP (snappy). Largura/altura são ajustadas para múltiplos de 4.",
        ),
        VideoCodec(
            "qtrle", "QuickTime Animation (RLE)", ("qtrle",),
            (), ("444",), (8,), alpha=True, rgb=True, fixed_pix=("rgb24", "argb"), interlace="preserve",
        ),
        VideoCodec(
            "uncompressed", "Sem compressão (YUV / RGB)", ("rawvideo",),
            (), ("420", "422", "444"), (8, 10, 12), alpha=True, rgb=True, interlace="preserve",
            note="10-bit usa v210/v410/r210; 12-bit depende do suporte do player/FFmpeg.",
        ),
        VideoCodec(
            "ffv1", "FFV1 (sem perdas)", ("ffv1",),
            ("lossless",), ("420", "422", "444"), (8, 10, 12, 16), alpha=True, rgb=True, interlace="preserve",
        ),
        VideoCodec(
            "mpeg2", "MPEG-2", ("mpeg2video",),
            ("crf", "vbr", "cbr", "2pass"), ("420", "422"), (8,),
            quality=Quality("Qscale", 1, 31, 4), interlace="native",
        ),
        VideoCodec(
            "mpeg1", "MPEG-1", ("mpeg1video",),
            ("crf", "vbr", "cbr", "2pass"), ("420",), (8,),
            quality=Quality("Qscale", 1, 31, 4),
        ),
        VideoCodec(
            "dv", "DV / DVCPRO", ("dvvideo",),
            (), ("420", "422"), (8,), profiles=_P_DV, default_profile="dv25_pal", interlace="native",
            note="O tamanho e a taxa de quadros são fixados pelo perfil (com barras se necessário).",
        ),
        VideoCodec(
            "mjpeg", "Motion JPEG", ("mjpeg",),
            ("crf",), ("420", "422", "444"), (8,),
            quality=Quality("Qscale", 1, 31, 3),
        ),
        VideoCodec(
            "xvid", "Xvid / DivX (MPEG-4 ASP)", ("libxvid", "mpeg4"),
            ("crf", "vbr", "cbr", "2pass"), ("420",), (8,),
            profiles=_P_XVID, default_profile="xvid", quality=Quality("Qscale", 1, 31, 4),
        ),
        VideoCodec(
            "wmv", "WMV / VC-1 (WMV 7/8)", ("wmv2", "wmv1"),
            ("crf", "vbr", "cbr"), ("420",), (8,),
            profiles=_P_WMV, default_profile="wmv2", quality=Quality("Qscale", 1, 31, 4),
            note="FFmpeg só codifica WMV 7/8; VC-1/WMV 9 é apenas decodificado.",
        ),
        VideoCodec(
            "theora", "Theora", ("libtheora",),
            ("crf", "vbr"), ("420", "422", "444"), (8,),
            quality=Quality("Qualidade", 0, 10, 7, lower_is_better=False),
        ),
        VideoCodec(
            "png", "PNG (vídeo, com alfa)", ("png",),
            (), ("444",), (8, 16), alpha=True, rgb=True, interlace="preserve",
        ),
        VideoCodec(
            "tiff", "TIFF (vídeo, com alfa)", ("tiff",),
            (), ("444",), (8, 16), alpha=True, rgb=True, interlace="preserve",
        ),
    )
}

# --------------------------------------------------------------------------- #
# Audio codecs
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class AudioCodec:
    """An audio codec the app can target: encoders, bitrates and whether it is lossless."""
    key: str
    label: str
    encoders: tuple[str, ...]
    lossless: bool = False
    bitrates: tuple[int, ...] = ()
    default_bitrate: int = 192
    note: str = ""


AUDIO_CODECS: dict[str, AudioCodec] = {
    c.key: c
    for c in (
        AudioCodec("pcm_s16", "PCM 16-bit", ("pcm_s16le",), lossless=True),
        AudioCodec("pcm_s24", "PCM 24-bit", ("pcm_s24le",), lossless=True),
        AudioCodec("pcm_f32", "PCM 32-bit float", ("pcm_f32le",), lossless=True),
        AudioCodec("flac", "FLAC", ("flac",), lossless=True),
        AudioCodec("alac", "ALAC (Apple Lossless)", ("alac",), lossless=True),
        AudioCodec("mp3", "MP3", ("libmp3lame",), bitrates=(96, 128, 160, 192, 256, 320), default_bitrate=192),
        AudioCodec("aac", "AAC-LC", ("aac",), bitrates=(96, 128, 160, 192, 256, 320), default_bitrate=192),
        AudioCodec(
            "he_aac", "HE-AAC", ("libfdk_aac",), bitrates=(32, 48, 64, 96, 128), default_bitrate=64,
            note="Requer FFmpeg com libfdk_aac.",
        ),
        AudioCodec("ac3", "AC3 (Dolby Digital)", ("ac3",), bitrates=(192, 256, 384, 448, 640), default_bitrate=448),
        AudioCodec("eac3", "E-AC3 (Dolby Digital Plus)", ("eac3",), bitrates=(192, 256, 384, 448, 640, 768), default_bitrate=448),
        AudioCodec("truehd", "Dolby TrueHD", ("truehd",), lossless=True, note="Codificador experimental do FFmpeg."),
        AudioCodec("opus", "Opus", ("libopus",), bitrates=(32, 64, 96, 128, 160, 192, 256), default_bitrate=128),
        AudioCodec("vorbis", "Vorbis", ("libvorbis", "vorbis"), bitrates=(64, 96, 128, 160, 192, 256, 320), default_bitrate=160),
        AudioCodec("wma", "WMA", ("wmav2",), bitrates=(64, 96, 128, 160, 192, 256), default_bitrate=128),
        AudioCodec("mp2", "MP2", ("mp2",), bitrates=(128, 192, 256, 320, 384), default_bitrate=192),
    )
}

# --------------------------------------------------------------------------- #
# Containers
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Container:
    """An output format (MP4, MOV, MKV...): extensions and which codecs it accepts."""
    key: str
    label: str
    extensions: tuple[str, ...]
    video: tuple[str, ...]
    audio: tuple[str, ...]
    # Extension -> FFmpeg muxer name when it differs from the default.
    muxers: dict[str, str] = field(default_factory=dict)
    default_muxer: str | None = None
    audio_only: bool = False
    # Fixed audio parameters (e.g. DV/GXF need 48 kHz PCM).
    force_sample_rate: int | None = None
    force_channels: int | None = None

    def muxer_for(self, ext: str) -> str | None:
        """FFmpeg muxer name for a file extension of this container."""
        return self.muxers.get(ext.lower().lstrip("."), self.default_muxer)


_ALL_VIDEO = tuple(VIDEO_CODECS)
_ALL_AUDIO = tuple(AUDIO_CODECS)
_PCM = ("pcm_s16", "pcm_s24", "pcm_f32")

CONTAINERS: dict[str, Container] = {
    c.key: c
    for c in (
        Container(
            "mp4", "MP4 (.mp4, .m4v)", ("mp4", "m4v"),
            ("h264", "hevc", "vvc", "av1", "vp9", "mpeg2", "xvid", "mjpeg", "xavc"),
            ("aac", "he_aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"),
            default_muxer="mp4",
        ),
        Container(
            "mov", "MOV (.mov)", ("mov",),
            ("prores", "dnxhr", "cineform", "h264", "hevc", "hap", "qtrle", "uncompressed", "mjpeg",
             "dv", "png", "tiff", "ffv1", "mpeg2", "xdcam", "xavc", "xvid"),
            _PCM + ("aac", "alac", "ac3", "eac3", "mp3"),
            default_muxer="mov",
        ),
        Container("mkv", "MKV (.mkv)", ("mkv",), _ALL_VIDEO, _ALL_AUDIO, default_muxer="matroska"),
        Container(
            "mxf", "MXF (.mxf)", ("mxf",),
            ("dnxhr", "xdcam", "xavc", "avcintra", "mpeg2", "h264", "prores"),
            ("pcm_s16", "pcm_s24"),
            default_muxer="mxf",
        ),
        Container(
            "avi", "AVI (.avi)", ("avi",),
            ("mjpeg", "xvid", "h264", "dv", "uncompressed", "ffv1", "png", "tiff", "mpeg2"),
            _PCM + ("mp3", "ac3", "aac", "mp2"),
            default_muxer="avi",
        ),
        Container("webm", "WebM (.webm)", ("webm",), ("vp8", "vp9", "av1"), ("opus", "vorbis"), default_muxer="webm"),
        Container(
            "mpegts", "MPEG-TS (.ts, .mts, .m2ts)", ("ts", "mts", "m2ts"),
            ("h264", "hevc", "mpeg2", "mpeg1", "vvc"),
            ("aac", "he_aac", "mp3", "ac3", "eac3", "mp2", "opus"),
            default_muxer="mpegts",
        ),
        Container(
            "mpegps", "MPEG-PS (.mpg, .vob)", ("mpg", "vob"),
            ("mpeg1", "mpeg2"), ("mp2", "mp3", "ac3"),
            muxers={"mpg": "mpeg", "vob": "vob"}, default_muxer="mpeg",
        ),
        Container(
            "flv", "FLV / F4V (.flv, .f4v)", ("flv", "f4v"),
            ("h264",), ("aac", "mp3"),
            muxers={"flv": "flv", "f4v": "f4v"}, default_muxer="flv",
        ),
        Container(
            "ogg", "OGG / OGV (.ogv, .ogg)", ("ogv", "ogg"),
            ("theora", "vp8"), ("vorbis", "opus", "flac"), default_muxer="ogg",
        ),
        Container(
            "asf", "WMV / ASF (.wmv, .asf)", ("wmv", "asf"),
            ("wmv",), ("wma", "mp3"), default_muxer="asf",
        ),
        Container(
            "gxf", "GXF (.gxf)", ("gxf",),
            ("mpeg2", "dv"), ("pcm_s16",), default_muxer="gxf", force_sample_rate=48000, force_channels=1,
        ),
        Container(
            "dv", "DV (.dv)", ("dv",),
            ("dv",), ("pcm_s16",), default_muxer="dv", force_sample_rate=48000, force_channels=2,
        ),
        Container("3gp", "3GP (.3gp)", ("3gp",), ("h264", "xvid"), ("aac", "he_aac"), default_muxer="3gp"),
        # Audio only
        Container("wav", "WAV (.wav)", ("wav",), (), _PCM, default_muxer="wav", audio_only=True),
        Container("aiff", "AIFF (.aiff)", ("aiff", "aif"), (), _PCM, default_muxer="aiff", audio_only=True),
        Container("flac", "FLAC (.flac)", ("flac",), (), ("flac",), default_muxer="flac", audio_only=True),
        Container("mp3", "MP3 (.mp3)", ("mp3",), (), ("mp3",), default_muxer="mp3", audio_only=True),
        Container(
            "aac", "AAC (.m4a, .aac)", ("m4a", "aac"), (), ("aac", "he_aac", "alac"),
            muxers={"m4a": "ipod", "aac": "adts"}, default_muxer="ipod", audio_only=True,
        ),
        Container("opus", "OPUS (.opus)", ("opus",), (), ("opus",), default_muxer="opus", audio_only=True),
    )
}

# Containers that are *input only* in FFmpeg (no muxer exists).
INPUT_ONLY_FORMATS: tuple[str, ...] = ("lxf",)

# --------------------------------------------------------------------------- #
# Images
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ImageFormat:
    """A still-image / image-sequence format (PNG, TIFF, EXR, JPEG...)."""
    key: str
    label: str
    extension: str
    encoder: str
    depths: tuple[int, ...] = (8,)
    alpha: bool = False
    quality: Quality | None = None
    lossless_option: bool = False
    # Extra selectable "compression" values (label list) – meaning depends on format.
    compressions: tuple[Option, ...] = ()


IMAGE_FORMATS: dict[str, ImageFormat] = {
    f.key: f
    for f in (
        ImageFormat("jpg", "JPEG (.jpg)", "jpg", "mjpeg", quality=Quality("Qualidade (%)", 1, 100, 92, False)),
        ImageFormat("jxl", "JPEG XL (.jxl)", "jxl", "libjxl", (8, 16), True, Quality("Qualidade (%)", 1, 100, 90, False), True),
        ImageFormat("png", "PNG (.png)", "png", "png", (8, 16), True, Quality("Compressão (0-9)", 0, 9, 6)),
        ImageFormat("webp", "WebP (.webp)", "webp", "libwebp", (8,), True, Quality("Qualidade (%)", 1, 100, 90, False), True),
        ImageFormat(
            "tiff", "TIFF (.tiff)", "tiff", "tiff", (8, 16), True,
            compressions=(
                Option("lzw", "LZW"), Option("deflate", "Deflate"),
                Option("packbits", "PackBits"), Option("raw", "Sem compressão"),
            ),
        ),
        ImageFormat("bmp", "BMP (.bmp)", "bmp", "bmp", (8,), True),
        ImageFormat("dpx", "DPX (.dpx)", "dpx", "dpx", (8, 10, 12, 16), True),
        ImageFormat(
            "exr", "OpenEXR (.exr)", "exr", "exr", (16, 32), True,
            compressions=(
                Option("zip16", "ZIP (16 linhas)"), Option("zip1", "ZIP (1 linha)"),
                Option("rle", "RLE"), Option("none", "Sem compressão"),
            ),
        ),
        ImageFormat("tga", "TGA (.tga)", "tga", "targa", (8,), True),
    )
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def codecs_for_container(container_key: str) -> list[VideoCodec]:
    """Video codecs allowed in a container."""
    c = CONTAINERS[container_key]
    return [VIDEO_CODECS[k] for k in c.video if k in VIDEO_CODECS]


def audio_codecs_for_container(container_key: str) -> list[AudioCodec]:
    """Audio codecs allowed in a container."""
    c = CONTAINERS[container_key]
    return [AUDIO_CODECS[k] for k in c.audio if k in AUDIO_CODECS]


def find_option(options: tuple[Option, ...], value: str) -> Option | None:
    """The option with the given value in a list of options (``None`` if absent)."""
    for o in options:
        if o.value == value:
            return o
    return None


# Rough 1080p30 H.264 baseline, scaled by pixel count/fps and codec efficiency.
_CODEC_EFFICIENCY = {
    "h264": 1.0, "hevc": 0.6, "vvc": 0.45, "av1": 0.5, "vp9": 0.65, "vp8": 1.2,
    "mpeg2": 2.2, "mpeg1": 3.0, "xvid": 1.8, "wmv": 2.0, "theora": 1.6, "mjpeg": 6.0,
}


def suggest_bitrate_kbps(codec_key: str, height: int, fps: float = 30.0) -> int:
    """Reasonable default video bitrate for a given codec and output height."""
    base = 8000 * (max(height, 90) / 1080) ** 1.8 * (max(fps, 1) / 30) ** 0.6
    value = base * _CODEC_EFFICIENCY.get(codec_key, 1.0)
    return int(max(100, round(value / 50) * 50))

def scan_choices(codec: VideoCodec | None, opt: Option | None = None) -> tuple[str, ...]:
    """Scan types ("progressive", "tff", "bff") that a codec / profile can produce."""
    if codec is None or not codec.interlace:
        return ("progressive",)
    if opt is not None and opt.scans:
        return opt.scans
    return ("progressive", "tff", "bff")


def settings_summary(s) -> str:  # noqa: ANN001 - ConvertSettings (settings.py imports nothing from here)
    """What a conversion produces, e.g. ``ProRes 422 HQ + PCM 24-bit · MOV`` (queue's "Encoder" column)."""
    from ..i18n import tr

    if s.output_kind in ("sequence", "image"):
        fmt = IMAGE_FORMATS.get(s.image_format)
        name = fmt.label.split(" (")[0] if fmt else s.image_format.upper()
        depth = f" {s.image_depth}-bit" if s.image_depth > 8 else ""
        return f"{tr('Sequência') if s.output_kind == 'sequence' else tr('Imagem')} {name}{depth}"
    parts: list[str] = []
    vc = VIDEO_CODECS.get(s.video_codec)
    if s.video_codec == "copy":
        parts.append(tr("vídeo original"))
    elif vc is not None:
        name = vc.label.split(" / ")[0].split(" (")[0]
        opt = find_option(vc.profiles, s.video_profile or vc.default_profile)
        if opt is not None and opt.label:
            name = opt.label if opt.label.split()[0].lower() in vc.label.lower() else f"{name} {opt.label}"
        if len(vc.depths) > 1 and s.bit_depth > 8:
            name += f" {s.bit_depth}-bit"
        parts.append(name)
    ac = AUDIO_CODECS.get(s.audio_codec)
    if s.audio_codec == "copy":
        parts.append(tr("áudio original"))
    elif ac is not None:
        audio = ac.label.split(" (")[0]
        if not ac.lossless and s.audio_bitrate_kbps:
            audio += f" {s.audio_bitrate_kbps} kbps"
        parts.append(audio)
    return " + ".join(parts) + f" · {s.container.upper()}"
