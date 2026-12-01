"""Unit tests for the command builder (no FFmpeg required)."""

from pathlib import Path

import pytest

from iris_transcode.core.builder import BuildError, build_convert, validate
from iris_transcode.core.ffmpeg import MediaInfo
from iris_transcode.core.pixfmt import resolve_pix_fmt
from iris_transcode.core.presets import AUDIO_CODECS, CONTAINERS, VIDEO_CODECS, suggest_bitrate_kbps
from iris_transcode.core.settings import ConvertSettings, quick_presets

SRC = Path("in.mov")
OUT = Path("out")


def build(**kw):
    return build_convert(SRC, OUT, ConvertSettings(**kw), None, None, "ffmpeg")


def flat(res, i=-1):
    return " ".join(res.commands[i])


def test_catalogue_is_consistent():
    for c in CONTAINERS.values():
        assert set(c.video) <= set(VIDEO_CODECS), c.key
        assert set(c.audio) <= set(AUDIO_CODECS), c.key
        assert c.extensions
    for v in VIDEO_CODECS.values():
        if v.profiles:
            assert v.default_profile in {p.value for p in v.profiles}, v.key
        assert v.encoders


def test_quick_presets_are_valid():
    for p in quick_presets():
        assert validate(p.settings) == [], p.name
        build_convert(SRC, OUT, p.settings, None, None, "ffmpeg")


def test_h264_crf_mp4():
    r = build(container="mp4", video_codec="h264", rate_mode="crf", quality=18, speed="slow", audio_codec="aac", audio_bitrate_kbps=160)
    s = flat(r)
    assert "-c:v libx264" in s and "-crf 18" in s and "-preset slow" in s
    assert "-b:a 160k" in s and "-movflags +faststart" in s and "-f mp4" in s
    assert "format=yuv420p" in s
    assert r.output.suffix == ".mp4"


def test_hevc_10bit_tag_and_pix():
    s = flat(build(container="mp4", video_codec="hevc", bit_depth=10, chroma="422"))
    assert "yuv422p10le" in s and "-tag:v hvc1" in s


def test_two_pass_produces_two_commands():
    r = build(container="mp4", video_codec="h264", rate_mode="2pass", bitrate_kbps=5000)
    assert len(r.commands) == 2
    first, second = (" ".join(c) for c in r.commands)
    assert "-pass:v 1" in first and "-f null" in first and "-an" in first
    assert "-pass:v 2" in second and "-b:v 5000k" in second
    # pass options must be scoped to video: FFmpeg 7+ would otherwise apply them to the audio encoder too
    assert "-pass " not in second and "-passlogfile " not in second and "-passlogfile:v" in second


def test_cbr_x264():
    s = flat(build(video_codec="h264", rate_mode="cbr", bitrate_kbps=4000))
    assert "-minrate 4000k" in s and "-maxrate 4000k" in s and "nal-hrd=cbr" in s


def test_prores_profiles_and_alpha():
    s = flat(build(container="mov", video_codec="prores", video_profile="4444", chroma="444", bit_depth=10, alpha=True, audio_codec="pcm_s24"))
    assert "-c:v prores_ks" in s and "-profile:v 4" in s and "yuva444p10le" in s and "pcm_s24le" in s
    s = flat(build(container="mov", video_codec="prores", video_profile="hq", alpha=True, audio_codec="pcm_s16"))
    assert "-profile:v 3" in s and "yuv422p10le" in s and "yuva" not in s


def test_dnxhr_mxf():
    s = flat(build(container="mxf", video_codec="dnxhr", video_profile="dnxhr_hqx", audio_codec="pcm_s24"))
    assert "-profile:v dnxhr_hqx" in s and "yuv422p10le" in s and "-f mxf" in s


def test_resolution_scaling_landscape_and_portrait():
    s = flat(build(resolution="720p"))
    assert "scale=-2:720" in s
    info = MediaInfo(width=1080, height=1920, has_video=True)
    r = build_convert(SRC, OUT, ConvertSettings(resolution="720p"), info, None, "ffmpeg")
    assert "scale=720:-2" in flat(r)


def test_dci_fixed_size_letterbox():
    s = flat(build(resolution="dci4k"))
    assert "scale=4096:2160:force_original_aspect_ratio=decrease" in s and "pad=4096:2160" in s


def test_8k():
    assert "scale=-2:4320" in flat(build(resolution="4320p"))


def test_fps_conversion():
    assert "fps=24000/1001" in flat(build(fps="23.976"))


def test_color_conversion_rec2020_limited():
    s = flat(build(container="mkv", video_codec="hevc", bit_depth=10, color_space="rec2020", color_range="limited"))
    assert "zscale=" in s and "p=2020" in s and "r=limited" in s
    assert "-color_primaries bt2020" in s and "-colorspace bt2020nc" in s


def test_full_range_tag():
    s = flat(build(color_range="full"))
    assert "-color_range pc" in s and "r=full" in s


def test_hdr_tonemap_chain():
    info = MediaInfo(width=3840, height=2160, has_video=True, color_transfer="smpte2084", color_primaries="bt2020", color_space="bt2020nc")
    r = build_convert(SRC, OUT, ConvertSettings(tonemap=True), info, None, "ffmpeg")
    s = flat(r)
    assert "tonemap=tonemap=hable" in s and "t=linear:npl=100" in s and "-colorspace bt709" in s


def test_alpha_unsupported_warns():
    r = build(video_codec="h264", alpha=True)
    assert any("alfa" in w for w in r.warnings)


def test_audio_only_flac_and_wav():
    r = build(container="flac", video_codec="none", audio_codec="flac")
    s = flat(r)
    assert "-vn" in s and "-c:a flac" in s and "-map 0:v:0?" not in s
    s = flat(build(container="aiff", video_codec="none", audio_codec="pcm_s24"))
    assert "pcm_s24be" in s


def test_audio_sample_rate_clamped():
    r = build(container="mp4", video_codec="h264", audio_codec="ac3", sample_rate="96000")
    assert "-ar 48000" in flat(r) and r.warnings


def test_forced_48k_for_dv():
    r = build(container="dv", video_codec="dv", video_profile="dv25_pal", audio_codec="pcm_s16")
    s = flat(r)
    assert "-ar 48000" in s and "scale=720:576" in s and "yuv420p" in s


def test_incompatible_codec_rejected():
    with pytest.raises(BuildError):
        build(container="webm", video_codec="h264")
    assert validate(ConvertSettings(container="mp4", video_codec="prores"))


def test_missing_encoder_error():
    from iris_transcode.core.ffmpeg import Capabilities

    caps = Capabilities(ffmpeg=Path("ffmpeg"), encoders={"libx264", "aac"}, filters=set())
    with pytest.raises(BuildError):
        build_convert(SRC, OUT, ConvertSettings(container="mp4", video_codec="hevc"), None, caps, "ffmpeg")


def test_image_sequence_and_single():
    r = build(output_kind="sequence", image_format="png", image_alpha=True)
    s = flat(r)
    assert "-c:v png" in s and "rgba" in s and "%06d.png" in s and r.make_dir
    r = build(output_kind="image", image_format="jpg", image_quality=90)
    assert "-frames:v 1" in flat(r) and "yuvj420p" in flat(r)
    s = flat(build(output_kind="sequence", image_format="exr", image_depth=32))
    assert "gbrpf32le" in s


def test_trim_uses_duration():
    s = flat(build(trim_start="00:00:10", trim_end="00:00:25"))
    assert "-ss 00:00:10" in s and "-t 15.000" in s


def test_pix_fmt_resolver_fallback():
    assert resolve_pix_fmt("yuv", "422", 10, False) == "yuv422p10le"
    assert resolve_pix_fmt("rgb", "444", 8, True) == "rgba"
    # encoder only supports 4:2:0 8-bit -> closest
    assert resolve_pix_fmt("yuv", "422", 10, False, {"yuv420p", "yuv444p"}) == "yuv444p"
    assert resolve_pix_fmt("rgb", "444", 16, False, {"rgb48be", "rgb24"}) == "rgb48be"


def test_bitrate_suggestion_scales():
    assert suggest_bitrate_kbps("h264", 2160) > suggest_bitrate_kbps("h264", 1080) > suggest_bitrate_kbps("h264", 480)
    assert suggest_bitrate_kbps("hevc", 1080) < suggest_bitrate_kbps("h264", 1080)
