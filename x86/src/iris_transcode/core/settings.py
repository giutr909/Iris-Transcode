"""User-facing conversion settings (serialisable, UI independent)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any


@dataclass
class ConvertSettings:
    # What to produce: "media" (video/audio file), "sequence" (image sequence), "image" (single frame)
    """Every option of the Converter page as plain data (what the builder turns into FFmpeg args)."""
    output_kind: str = "media"

    # --- container / video --------------------------------------------------
    container: str = "mp4"
    extension: str = ""  # empty: first extension of the container
    video_codec: str = "h264"  # key from VIDEO_CODECS, "copy" or "none"
    video_profile: str = ""
    resolution: str = "source"
    custom_width: int = 0
    custom_height: int = 0
    fit_mode: str = "fit"  # fixed-size outputs: fit (letterbox) | crop | stretch
    fps: str = "source"
    scan: str = "auto"  # auto (keep the source's) | progressive | tff | bff (interlaced)
    rate_mode: str = "crf"
    quality: int = -1  # -1: codec default
    bitrate_kbps: int = 0  # 0: automatic suggestion
    speed: str = "medium"
    color_model: str = "yuv"  # yuv | rgb
    chroma: str = "420"
    bit_depth: int = 8
    alpha: bool = False

    # --- colour -------------------------------------------------------------
    color_space: str = "auto"
    color_range: str = "auto"
    tonemap: bool = False  # HDR -> SDR when the source is HDR and the target is SDR
    tonemap_algorithm: str = "hable"

    # --- audio --------------------------------------------------------------
    audio_codec: str = "aac"  # key from AUDIO_CODECS, "copy" or "none"
    audio_bitrate_kbps: int = 0  # 0: codec default
    sample_rate: str = "source"
    channels: str = "source"
    all_audio_tracks: bool = False

    # --- images -------------------------------------------------------------
    image_format: str = "png"
    image_quality: int = -1
    image_compression: str = ""
    image_depth: int = 8
    image_alpha: bool = False
    image_fps: str = "source"  # for sequences
    image_start_number: int = 1

    # --- misc ---------------------------------------------------------------
    trim_start: str = ""  # HH:MM:SS(.ms) or seconds
    trim_end: str = ""
    extra_args: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Settings as a plain dict (for JSON / XML)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConvertSettings:
        """Settings from a dict, ignoring unknown keys (old/new versions stay compatible)."""
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def copy(self, **changes: Any) -> ConvertSettings:
        """A copy with some fields changed."""
        data = self.to_dict()
        data.update(changes)
        return ConvertSettings(**data)


@dataclass
class QuickPreset:
    """A built-in preset listed under “Presets…” on the Converter page."""
    name: str
    description: str
    settings: ConvertSettings = field(default_factory=ConvertSettings)


def quick_presets() -> list[QuickPreset]:
    """The built-in presets (web, editing, archiving, audio, image sequence)."""
    s = ConvertSettings
    return [
        QuickPreset("Web universal — MP4 H.264 1080p", "Compatível com praticamente tudo.",
                    s(container="mp4", video_codec="h264", resolution="1080p", rate_mode="crf", quality=21,
                      audio_codec="aac", audio_bitrate_kbps=192)),
        QuickPreset("Web leve — MP4 H.264 720p", "Arquivos pequenos para compartilhar.",
                    s(container="mp4", video_codec="h264", resolution="720p", rate_mode="crf", quality=24,
                      audio_codec="aac", audio_bitrate_kbps=128)),
        QuickPreset("Alta compressão — MKV HEVC 10-bit", "Menor tamanho, qualidade alta.",
                    s(container="mkv", video_codec="hevc", chroma="420", bit_depth=10, rate_mode="crf", quality=24,
                      audio_codec="opus", audio_bitrate_kbps=128)),
        QuickPreset("Moderno — WebM AV1", "AV1 com áudio Opus.",
                    s(container="webm", video_codec="av1", bit_depth=10, rate_mode="crf", quality=32,
                      audio_codec="opus", audio_bitrate_kbps=128)),
        QuickPreset("Edição — ProRes 422 HQ (MOV)", "Intermediário para NLEs.",
                    s(container="mov", video_codec="prores", video_profile="hq", chroma="422", bit_depth=10,
                      audio_codec="pcm_s24")),
        QuickPreset("Edição — ProRes 4444 com alfa (MOV)", "Mantém transparência.",
                    s(container="mov", video_codec="prores", video_profile="4444", chroma="444", bit_depth=10,
                      alpha=True, audio_codec="pcm_s24")),
        QuickPreset("Edição — DNxHR HQ (MXF)", "Avid / broadcast.",
                    s(container="mxf", video_codec="dnxhr", video_profile="dnxhr_hq", chroma="422", bit_depth=8,
                      audio_codec="pcm_s24")),
        QuickPreset("Arquivamento — FFV1 MKV", "Sem perdas.",
                    s(container="mkv", video_codec="ffv1", rate_mode="lossless", chroma="422", bit_depth=10,
                      audio_codec="flac")),
        QuickPreset("Áudio — MP3 320 kbps", "Somente áudio.",
                    s(container="mp3", video_codec="none", audio_codec="mp3", audio_bitrate_kbps=320)),
        QuickPreset("Áudio — FLAC", "Sem perdas.",
                    s(container="flac", video_codec="none", audio_codec="flac")),
        QuickPreset("Áudio — WAV 24-bit", "PCM não comprimido.",
                    s(container="wav", video_codec="none", audio_codec="pcm_s24")),
        QuickPreset("Sequência PNG (com alfa)", "Um arquivo por quadro.",
                    s(output_kind="sequence", image_format="png", image_alpha=True)),
    ]
