"""GPU render (Settings → Renderização): policy, builder integration and fallbacks — no FFmpeg needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from iris_transcode.core.builder import build_convert
from iris_transcode.core.downloader import mp4_compat_args
from iris_transcode.core.hwaccel import FAMILY_BY_KEY, HwChoice, HwProbe, RenderPolicy, rate_args, speed_args
from iris_transcode.core.settings import ConvertSettings

SRC, OUT = Path("in.mp4"), Path("out")

AMD = HwProbe(encoders={"h264_amf": [8], "hevc_amf": [8], "h264_mf": [8], "hevc_mf": [8]}, gpus=["AMD test"])
NVIDIA = HwProbe(encoders={"h264_nvenc": [8], "hevc_nvenc": [8, 10], "av1_nvenc": [8, 10]})
HYBRID = HwProbe(encoders={"h264_qsv": [8], "hevc_qsv": [8, 10], "h264_nvenc": [8], "hevc_nvenc": [8, 10]})
VAAPI = HwProbe(encoders={"h264_vaapi": [8], "hevc_vaapi": [8, 10]}, devices={"vaapi": "/dev/dri/renderD129"})
NONE = HwProbe()


def cmd(s: ConvertSettings, render: RenderPolicy | None):
    res = build_convert(SRC, OUT, s, None, None, "ffmpeg", render=render)
    return res, res.commands[-1]


def venc(command: list[str]) -> str:
    return command[command.index("-c:v") + 1]


# --------------------------------------------------------------------------- policy


def test_cpu_mode_and_no_probe_never_use_gpu():
    assert RenderPolicy("cpu", "auto", NVIDIA).choose("h264", 8) == (None, "")
    assert RenderPolicy("auto", "auto", None).choose("h264", 8) == (None, "")


def test_auto_prefers_vendor_api_and_skips_media_foundation():
    choice, _ = RenderPolicy("auto", "auto", AMD).choose("h264", 8)
    assert choice.encoder == "h264_amf"
    only_mf = HwProbe(encoders={"h264_mf": [8]})
    assert RenderPolicy("auto", "auto", only_mf).choose("h264", 8) == (None, "nogpu")
    assert RenderPolicy("gpu", "auto", only_mf).choose("h264", 8)[0].encoder == "h264_mf"


def test_auto_leaves_slow_presets_to_the_cpu_but_gpu_mode_does_not():
    assert RenderPolicy("auto", "auto", NVIDIA).choose("h264", 8, "slowest") == (None, "")
    assert RenderPolicy("gpu", "auto", NVIDIA).choose("h264", 8, "slowest")[0].encoder == "h264_nvenc"


def test_preferred_family_wins_and_missing_family_falls_back():
    assert RenderPolicy("gpu", "qsv", HYBRID).choose("hevc", 10)[0].encoder == "hevc_qsv"
    assert RenderPolicy("gpu", "auto", HYBRID).choose("hevc", 10)[0].encoder == "hevc_nvenc"  # priority order
    assert RenderPolicy("gpu", "amf", HYBRID).choose("h264", 8)[0].family.key in ("nvenc", "qsv")


def test_reasons():
    assert RenderPolicy("gpu", "auto", AMD).choose("av1", 8) == (None, "codec")
    assert RenderPolicy("gpu", "auto", AMD).choose("hevc", 10) == (None, "depth")
    assert RenderPolicy("gpu", "auto", NONE).choose("h264", 8) == (None, "nogpu")


# --------------------------------------------------------------------------- builder


def test_h264_crf_goes_to_amf_with_cqp_and_nv12():
    res, c = cmd(ConvertSettings(video_codec="h264", quality=20), RenderPolicy("auto", "auto", AMD))
    assert venc(c) == "h264_amf"
    assert c[c.index("-rc") + 1] == "cqp" and c[c.index("-qp_p") + 1] == "22"
    assert c[c.index("-vf") + 1].endswith("format=nv12")
    assert "-preset" not in c  # no libx264 preset leaking into the GPU encoder
    assert res.gpu and res.gpu.encoder == "h264_amf"
    assert res.fallback and venc(res.fallback.commands[-1]) == "libx264"
    assert res.fallback.output == res.output  # same file name if the CPU has to redo it


def test_cpu_build_unchanged_without_policy():
    res, c = cmd(ConvertSettings(video_codec="h264"), None)
    assert venc(c) == "libx264" and res.gpu is None and res.fallback is None
    _res2, c2 = cmd(ConvertSettings(video_codec="h264"), RenderPolicy("cpu", "auto", NVIDIA))
    assert c2 == c


@pytest.mark.parametrize("changes, why", [
    ({"chroma": "422"}, "4:2:2"),
    ({"rate_mode": "2pass"}, "2 passagens"),
    ({"rate_mode": "lossless"}, "sem perdas"),
    ({"bit_depth": 10}, "10-bit"),
    ({"scan": "tff"}, "entrelaçada"),
])
def test_gpu_never_degrades_the_output(changes, why):
    s = ConvertSettings(video_codec="h264", **changes)
    res, c = cmd(s, RenderPolicy("gpu", "auto", AMD))
    assert venc(c).startswith("lib")
    assert any(why in w for w in res.warnings), res.warnings
    res_auto, _ = cmd(s, RenderPolicy("auto", "auto", AMD))
    assert not any("GPU" in w for w in res_auto.warnings)  # automatic mode picks the CPU quietly


def test_hevc_10bit_on_nvenc_uses_p010_and_hvc1_tag():
    s = ConvertSettings(container="mp4", video_codec="hevc", bit_depth=10, quality=24)
    _res, c = cmd(s, RenderPolicy("auto", "auto", NVIDIA))
    assert venc(c) == "hevc_nvenc"
    assert c[c.index("-vf") + 1].endswith("format=p010le")
    assert c[c.index("-cq") + 1] == "24" and c[c.index("-b:v") + 1] == "0"
    assert c[c.index("-tag:v") + 1] == "hvc1"


def test_bitrate_modes_on_gpu():
    s = ConvertSettings(video_codec="h264", rate_mode="cbr", bitrate_kbps=8000)
    _res, c = cmd(s, RenderPolicy("gpu", "auto", NVIDIA))
    assert c[c.index("-rc") + 1] == "cbr" and c[c.index("-b:v") + 1] == "8000k" and c[c.index("-maxrate") + 1] == "8000k"


def test_vaapi_uploads_frames_and_sets_device_before_input():
    _res, c = cmd(ConvertSettings(video_codec="hevc"), RenderPolicy("auto", "auto", VAAPI))
    assert venc(c) == "hevc_vaapi"
    assert c.index("-init_hw_device") < c.index("-i")
    assert "vaapi=iris:/dev/dri/renderD129" in c
    assert c[c.index("-vf") + 1].endswith("format=nv12,hwupload")


def test_codecs_without_gpu_encoders_stay_on_cpu():
    for s in (ConvertSettings(container="mov", video_codec="prores", audio_codec="pcm_s24"),
              ConvertSettings(container="mkv", video_codec="ffv1", rate_mode="lossless", audio_codec="flac")):
        res, c = cmd(s, RenderPolicy("gpu", "auto", NVIDIA))
        assert res.gpu is None and not any("GPU" in w for w in res.warnings)


def test_image_outputs_ignore_gpu():
    res = build_convert(SRC, OUT, ConvertSettings(output_kind="image"), None, None, "ffmpeg",
                        render=RenderPolicy("gpu", "auto", NVIDIA))
    assert res.gpu is None


# --------------------------------------------------------------------------- arguments


@pytest.mark.parametrize("fam", ["nvenc", "qsv", "amf", "vaapi", "mf"])
@pytest.mark.parametrize("mode", ["crf", "vbr", "cbr"])
def test_every_family_has_rate_control(fam, mode):
    enc = FAMILY_BY_KEY[fam].encoders["h264"]
    args = rate_args(HwChoice(FAMILY_BY_KEY[fam], "h264", enc), mode, 20, 5000)
    assert args and all(isinstance(a, str) for a in args)
    if mode != "crf":
        assert "5000k" in args


def test_av1_quality_scales():
    nv = rate_args(HwChoice(FAMILY_BY_KEY["nvenc"], "av1", "av1_nvenc"), "crf", 63, 0)
    assert nv[nv.index("-cq") + 1] == "51"
    amf = rate_args(HwChoice(FAMILY_BY_KEY["amf"], "av1", "av1_amf"), "crf", 63, 0)
    assert amf[amf.index("-qp_p") + 1] == "255"


def test_speed_presets():
    assert speed_args(HwChoice(FAMILY_BY_KEY["nvenc"], "h264", "h264_nvenc"), "slowest")[:2] == ["-preset", "p7"]
    assert speed_args(HwChoice(FAMILY_BY_KEY["amf"], "h264", "h264_amf"), "fastest") == ["-quality", "speed"]
    assert speed_args(HwChoice(FAMILY_BY_KEY["mf"], "h264", "h264_mf"), "medium") == []


def test_probe_roundtrip_and_summary():
    p = HwProbe.from_dict({**NVIDIA.to_dict(), "encoders": {**NVIDIA.encoders, "bogus_enc": [8]}})
    assert "bogus_enc" not in p.encoders
    assert p.summary() == "H.264, HEVC 10-bit, AV1 10-bit (NVIDIA NVENC)"


# --------------------------------------------------------------------------- downloads


def test_download_compat_on_gpu():
    choice = RenderPolicy("auto", "auto", AMD).choose("h264", 8)[0]
    a = mp4_compat_args("vp9", "opus", True, 30.0, gpu=choice)
    assert a[a.index("-c:v") + 1] == "h264_amf" and a[a.index("-qp_p") + 1] == "19"
    assert "-fps_mode" in a and a[a.index("-vf") + 1] == "format=nv12"
    cpu = mp4_compat_args("vp9", "opus", True, 30.0)
    assert cpu[cpu.index("-c:v") + 1] == "libx264"
    mf = mp4_compat_args("vp9", "opus", True, 30.0, gpu=RenderPolicy("gpu", "mf", AMD).choose("h264", 8)[0])
    assert "-hw_encoding" in mf and "-profile:v" not in mf
