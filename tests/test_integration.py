"""End-to-end conversions against a real FFmpeg (skipped when FFmpeg is missing)."""

import json
import subprocess
import threading
from pathlib import Path

import pytest

from iris_transcode.core.builder import BuildError, build_convert
from iris_transcode.core.converter import run_commands
from iris_transcode.core.ffmpeg import Capabilities, find_ffmpeg, probe
from iris_transcode.core.settings import ConvertSettings

FFMPEG = find_ffmpeg()
pytestmark = [pytest.mark.ffmpeg, pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not found")]


@pytest.fixture(scope="session")
def caps():
    return Capabilities.detect(FFMPEG)


@pytest.fixture(scope="session")
def src(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("src")
    out = d / "source.mkv"
    subprocess.run(
        [str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=1",
         "-f", "lavfi", "-i", "sine=f=440:d=1:sample_rate=48000", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(out)],
        check=True,
    )
    return out


@pytest.fixture(scope="session")
def alpha_src(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("alpha") / "alpha.mov"
    subprocess.run(
        [str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=1,format=rgba,colorchannelmixer=aa=0.5",
         "-c:v", "qtrle", "-pix_fmt", "argb", str(out)],
        check=True,
    )
    return out


def convert(src, tmp_path, caps, **kw):
    s = ConvertSettings(**kw)
    info = probe(src, FFMPEG)
    try:
        res = build_convert(src, tmp_path, s, info, caps, str(FFMPEG))
    except BuildError as exc:
        pytest.skip(str(exc))
    run_commands(res, 1.0, lambda *_: None, threading.Event())
    return res, info


def streams(path: Path) -> dict:
    ffprobe = FFMPEG.with_name(FFMPEG.name.replace("ffmpeg", "ffprobe"))
    out = subprocess.run([str(ffprobe), "-v", "error", "-print_format", "json", "-show_streams", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


VIDEO_CASES = {
    "h264-mp4": dict(container="mp4", video_codec="h264", quality=28, speed="fastest"),
    "h264-10bit-422-mkv": dict(container="mkv", video_codec="h264", chroma="422", bit_depth=10, speed="fastest"),
    "h264-cbr-ts": dict(container="mpegts", video_codec="h264", rate_mode="cbr", bitrate_kbps=800, speed="fastest", audio_codec="ac3"),
    "h264-2pass": dict(container="mp4", video_codec="h264", rate_mode="2pass", bitrate_kbps=800, speed="fastest"),
    "h264-lossless": dict(container="mkv", video_codec="h264", rate_mode="lossless", speed="fastest"),
    "hevc-mp4": dict(container="mp4", video_codec="hevc", quality=30, speed="fastest"),
    "hevc-12bit-444": dict(container="mkv", video_codec="hevc", chroma="444", bit_depth=12, speed="fastest"),
    "av1-webm": dict(container="webm", video_codec="av1", quality=40, speed="fastest", audio_codec="opus"),
    "av1-2pass": dict(container="mkv", video_codec="av1", rate_mode="2pass", bitrate_kbps=500, speed="fastest"),
    "vp9-webm": dict(container="webm", video_codec="vp9", quality=40, speed="fastest", audio_codec="opus"),
    "vp9-alpha": dict(container="webm", video_codec="vp9", alpha=True, quality=40, speed="fastest", audio_codec="vorbis"),
    "vp8-webm": dict(container="webm", video_codec="vp8", speed="fastest", audio_codec="vorbis"),
    "vvc-mkv": dict(container="mkv", video_codec="vvc", bit_depth=10, quality=40, speed="fastest"),
    "prores-proxy": dict(container="mov", video_codec="prores", video_profile="proxy", audio_codec="pcm_s16"),
    "prores-hq": dict(container="mov", video_codec="prores", video_profile="hq", audio_codec="pcm_s24"),
    "prores-4444xq": dict(container="mov", video_codec="prores", video_profile="4444xq", audio_codec="pcm_f32"),
    "dnxhr-lb": dict(container="mxf", video_codec="dnxhr", video_profile="dnxhr_lb", audio_codec="pcm_s16"),
    "dnxhr-sq-mov": dict(container="mov", video_codec="dnxhr", video_profile="dnxhr_sq", audio_codec="pcm_s16"),
    "dnxhr-hqx": dict(container="mov", video_codec="dnxhr", video_profile="dnxhr_hqx", audio_codec="pcm_s16"),
    "dnxhr-444": dict(container="mov", video_codec="dnxhr", video_profile="dnxhr_444", audio_codec="pcm_s16"),
    "cineform": dict(container="mov", video_codec="cineform", audio_codec="pcm_s16"),
    "cineform-alpha": dict(container="mov", video_codec="cineform", alpha=True, color_model="rgb", chroma="444", bit_depth=12, audio_codec="pcm_s16"),
    "xdcam422": dict(container="mxf", video_codec="xdcam", video_profile="hd422_50", audio_codec="pcm_s24"),
    "xdcam35": dict(container="mxf", video_codec="xdcam", video_profile="hd35", audio_codec="pcm_s16"),
    "xavc-intra": dict(container="mxf", video_codec="xavc", video_profile="xavc_intra_100", speed="fastest", audio_codec="pcm_s24"),
    "xavc-lgop-mp4": dict(container="mp4", video_codec="xavc", video_profile="xavc_lgop_50", speed="fastest"),
    "avcintra100": dict(container="mxf", video_codec="avcintra", video_profile="avci100", audio_codec="pcm_s24"),
    "hap": dict(container="mov", video_codec="hap", video_profile="hap", audio_codec="pcm_s16"),
    "hap-alpha": dict(container="mov", video_codec="hap", video_profile="hap_alpha", alpha=True, audio_codec="pcm_s16"),
    "qtrle": dict(container="mov", video_codec="qtrle", audio_codec="pcm_s16"),
    "qtrle-alpha": dict(container="mov", video_codec="qtrle", alpha=True, audio_codec="pcm_s16"),
    "raw-yuv8-mov": dict(container="mov", video_codec="uncompressed", chroma="422", bit_depth=8, audio_codec="pcm_s16"),
    "raw-v210-mov": dict(container="mov", video_codec="uncompressed", chroma="422", bit_depth=10, audio_codec="pcm_s24"),
    "raw-yuv8-mkv": dict(container="mkv", video_codec="uncompressed", chroma="420", bit_depth=8, audio_codec="pcm_s16"),
    "raw-v410-mov": dict(container="mov", video_codec="uncompressed", chroma="444", bit_depth=10, audio_codec="pcm_s16"),
    "raw-r210-mov": dict(container="mov", video_codec="uncompressed", color_model="rgb", bit_depth=10, audio_codec="pcm_s16"),
    "raw-rgb-avi": dict(container="avi", video_codec="uncompressed", color_model="rgb", chroma="444", audio_codec="pcm_s16"),
    "raw-rgba-mkv": dict(container="mkv", video_codec="uncompressed", color_model="rgb", alpha=True, chroma="444", audio_codec="pcm_s16"),
    "ffv1": dict(container="mkv", video_codec="ffv1", rate_mode="lossless", chroma="422", bit_depth=10, audio_codec="flac"),
    "ffv1-alpha": dict(container="mkv", video_codec="ffv1", rate_mode="lossless", alpha=True, chroma="444", audio_codec="flac"),
    "mpeg2-ps": dict(container="mpegps", video_codec="mpeg2", audio_codec="mp2"),
    "mpeg2-vob": dict(container="mpegps", extension="vob", video_codec="mpeg2", audio_codec="ac3"),
    "mpeg1": dict(container="mpegps", video_codec="mpeg1", audio_codec="mp2"),
    "mpeg2-422-2pass": dict(container="mpegts", video_codec="mpeg2", chroma="422", rate_mode="2pass", bitrate_kbps=2000, audio_codec="mp2"),
    "dv25-pal": dict(container="dv", video_codec="dv", video_profile="dv25_pal", audio_codec="pcm_s16"),
    "dvcpro50": dict(container="mov", video_codec="dv", video_profile="dvcpro50_pal", audio_codec="pcm_s16"),
    "dvcpro-hd": dict(container="mxf", video_codec="dv", video_profile="dvcpro_hd_1080i50", audio_codec="pcm_s16"),
    "mjpeg-avi": dict(container="avi", video_codec="mjpeg", chroma="422", audio_codec="pcm_s16"),
    "xvid-avi": dict(container="avi", video_codec="xvid", video_profile="xvid", audio_codec="mp3"),
    "divx-avi-2pass": dict(container="avi", video_codec="xvid", video_profile="divx", rate_mode="2pass", bitrate_kbps=800, audio_codec="mp3"),
    "wmv2": dict(container="asf", extension="wmv", video_codec="wmv", audio_codec="wma"),
    "theora": dict(container="ogg", extension="ogv", video_codec="theora", audio_codec="vorbis"),
    "png-mov": dict(container="mov", video_codec="png", alpha=True, audio_codec="pcm_s16"),
    "tiff-mov": dict(container="mov", video_codec="tiff", audio_codec="pcm_s16"),
    "flv": dict(container="flv", video_codec="h264", speed="fastest", audio_codec="aac"),
    "f4v": dict(container="flv", extension="f4v", video_codec="h264", speed="fastest", audio_codec="aac"),
    "3gp": dict(container="3gp", video_codec="h264", speed="fastest", audio_codec="aac"),
    "gxf": dict(container="gxf", video_codec="mpeg2", audio_codec="pcm_s16", resolution="576p", fps="25"),
    "copy": dict(container="mkv", video_codec="copy", audio_codec="copy"),
    "scale-4k": dict(container="mp4", video_codec="h264", resolution="2160p", speed="fastest"),
    "scale-dci2k-crop": dict(container="mp4", video_codec="h264", resolution="dci2k", fit_mode="crop", speed="fastest"),
    "fps-23976": dict(container="mp4", video_codec="h264", fps="23.976", speed="fastest"),
    "color-p3-full": dict(container="mkv", video_codec="hevc", bit_depth=10, color_space="dcip3", color_range="full", speed="fastest"),
    "color-srgb": dict(container="mp4", video_codec="h264", color_space="srgb", speed="fastest"),
    "color-2020": dict(container="mkv", video_codec="hevc", bit_depth=10, color_space="rec2020", speed="fastest"),
}


@pytest.mark.parametrize("name", list(VIDEO_CASES))
def test_video_case(name, src, tmp_path, caps):
    res, _ = convert(src, tmp_path, caps, **VIDEO_CASES[name])
    assert res.output.exists() and res.output.stat().st_size > 0, res.commands
    if VIDEO_CASES[name].get("video_codec") != "copy":
        assert streams(res.output)["streams"]


AUDIO_CASES = {
    "wav16": dict(container="wav", video_codec="none", audio_codec="pcm_s16"),
    "wav24": dict(container="wav", video_codec="none", audio_codec="pcm_s24", sample_rate="96000"),
    "wav32f": dict(container="wav", video_codec="none", audio_codec="pcm_f32"),
    "aiff16": dict(container="aiff", video_codec="none", audio_codec="pcm_s16"),
    "aiff24": dict(container="aiff", video_codec="none", audio_codec="pcm_s24"),
    "aiff32f": dict(container="aiff", video_codec="none", audio_codec="pcm_f32"),
    "flac": dict(container="flac", video_codec="none", audio_codec="flac"),
    "mp3": dict(container="mp3", video_codec="none", audio_codec="mp3", audio_bitrate_kbps=256),
    "aac-m4a": dict(container="aac", extension="m4a", video_codec="none", audio_codec="aac"),
    "aac-adts": dict(container="aac", extension="aac", video_codec="none", audio_codec="aac"),
    "alac": dict(container="aac", extension="m4a", video_codec="none", audio_codec="alac"),
    "he-aac": dict(container="aac", extension="m4a", video_codec="none", audio_codec="he_aac"),
    "opus": dict(container="opus", video_codec="none", audio_codec="opus", sample_rate="44100"),
    "ac3-mp4": dict(container="mp4", video_codec="h264", speed="fastest", audio_codec="ac3", channels="6"),
    "eac3-mp4": dict(container="mp4", video_codec="h264", speed="fastest", audio_codec="eac3"),
    "truehd-mkv": dict(container="mkv", video_codec="none", audio_codec="truehd"),
    "vorbis-ogg": dict(container="ogg", extension="ogg", video_codec="none", audio_codec="vorbis"),
    "mono-48k": dict(container="wav", video_codec="none", audio_codec="pcm_s16", channels="1", sample_rate="48000"),
}


@pytest.mark.parametrize("name", list(AUDIO_CASES))
def test_audio_case(name, src, tmp_path, caps):
    res, _ = convert(src, tmp_path, caps, **AUDIO_CASES[name])
    assert res.output.exists() and res.output.stat().st_size > 0


IMAGE_CASES = {
    "png-seq": dict(output_kind="sequence", image_format="png"),
    "png16-alpha": dict(output_kind="sequence", image_format="png", image_depth=16, image_alpha=True),
    "jpg": dict(output_kind="image", image_format="jpg"),
    "jxl": dict(output_kind="image", image_format="jxl"),
    "webp": dict(output_kind="image", image_format="webp"),
    "webp-alpha": dict(output_kind="image", image_format="webp", image_alpha=True, image_quality=100),
    "tiff16": dict(output_kind="image", image_format="tiff", image_depth=16, image_alpha=True),
    "bmp": dict(output_kind="image", image_format="bmp"),
    "dpx10": dict(output_kind="sequence", image_format="dpx", image_depth=10),
    "dpx16": dict(output_kind="sequence", image_format="dpx", image_depth=16),
    "exr-float": dict(output_kind="sequence", image_format="exr", image_depth=32, image_alpha=True),
    "exr-half": dict(output_kind="sequence", image_format="exr", image_depth=16),
    "tga": dict(output_kind="image", image_format="tga", image_alpha=True),
}


@pytest.mark.parametrize("name", list(IMAGE_CASES))
def test_image_case(name, src, tmp_path, caps):
    res, _ = convert(src, tmp_path, caps, **IMAGE_CASES[name])
    if res.make_dir:
        assert any(res.make_dir.iterdir())
    else:
        assert res.output.exists() and res.output.stat().st_size > 0


def test_alpha_preserved_prores4444(alpha_src, tmp_path, caps):
    res, _ = convert(alpha_src, tmp_path, caps, container="mov", video_codec="prores", video_profile="4444",
                     chroma="444", bit_depth=10, alpha=True, audio_codec="none")
    assert streams(res.output)["streams"][0]["pix_fmt"].startswith("yuva444p")


@pytest.fixture(scope="session")
def hdr_src(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("hdr") / "hdr.mkv"
    subprocess.run(
        [str(FFMPEG), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=1", "-vf", "format=yuv420p10le",
         "-c:v", "libx265", "-preset", "ultrafast", "-color_primaries", "bt2020", "-color_trc", "smpte2084",
         "-colorspace", "bt2020nc", "-x265-params", "log-level=error", str(out)],
        check=True,
    )
    return out


@pytest.mark.parametrize("algo", ["hable", "mobius", "reinhard"])
def test_hdr_to_sdr_tonemap(hdr_src, tmp_path, caps, algo):
    if not (caps.has_filter("zscale") and caps.has_filter("tonemap")):
        pytest.skip("zscale/tonemap missing")
    res, info = convert(hdr_src, tmp_path, caps, container="mp4", video_codec="h264", tonemap=True,
                        tonemap_algorithm=algo, speed="fastest", audio_codec="none")
    assert info.is_hdr
    st = streams(res.output)["streams"][0]
    assert st["pix_fmt"] == "yuv420p"
    assert st.get("color_transfer") == "bt709"
