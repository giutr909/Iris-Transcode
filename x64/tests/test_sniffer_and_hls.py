"""Tests for browser sniffer classification, HLS fallback, DRM manifest detection, and direct images."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from iris_transcode.core import downloader, sniffer
from iris_transcode.core.jobs import Job


def test_sniffer_classify_hls_dash_segments_video_audio() -> None:
    assert sniffer.classify("https://cdn.example.com/live/master.m3u8") == "hls"
    assert sniffer.classify("https://cdn.example.com/stream?file=index.m3u8&token=abc") == "hls"
    assert sniffer.classify("https://cdn.example.com/manifest", "application/vnd.apple.mpegurl") == "hls"
    assert sniffer.classify("https://cdn.example.com/stream/manifest.mpd?t=1") == "dash"
    assert sniffer.classify("https://cdn.example.com/seg-1.ts") is None
    assert sniffer.classify("https://cdn.example.com/chunk.m4s", "video/iso.segment") is None
    assert sniffer.classify("https://cdn.example.com/video.mp4") == "video"
    assert sniffer.classify("https://cdn.example.com/audio.m4a") == "audio"


def test_manifest_drm_ignores_generic_content_protection() -> None:
    plain_mpd = '<MPD><Period><AdaptationSet><ContentProtection schemeIdUri="urn:mpeg:dash:mp4protection:2011"/></AdaptationSet></Period></MPD>'
    assert downloader.manifest_drm(plain_mpd) == ""

    widevine_mpd = '<MPD><ContentProtection schemeIdUri="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"/></MPD>'
    assert downloader.manifest_drm(widevine_mpd) == "Widevine"

    fairplay_m3u8 = '#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://key"'
    assert downloader.manifest_drm(fairplay_m3u8) == "FairPlay"


def test_fetch_info_and_download_direct_image(tmp_path: Path) -> None:
    url = "https://cdn.example.com/photo.png"
    opts = downloader.DownloadOptions(url=url, out_dir=tmp_path)

    class FakeYDL:
        def __init__(self, o: dict) -> None:
            self.params = o

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def add_post_processor(self, *_args, **_kwargs) -> None:
            pass

        def extract_info(self, *_args, **_kwargs):
            raise downloader.DownloadError("ERROR: Unsupported URL")

        def urlopen(self, _req):
            class _Resp:
                headers = {"Content-Type": "image/png", "Content-Length": "4"}

                def __init__(self) -> None:
                    self._done = False

                def __enter__(self):
                    return self

                def __exit__(self, *args) -> None:
                    pass

                def read(self, _n: int) -> bytes:
                    if self._done:
                        return b""
                    self._done = True
                    return b"PNG!"

            return _Resp()

    with patch("yt_dlp.YoutubeDL", FakeYDL):
        info = downloader.fetch_info(opts)
        assert info["images_only"] is True
        assert info["extractor"] == "DirectImage"
        assert len(info["media"]) == 1

        job = Job("download", "img", lambda _j: tmp_path)
        paths = downloader.download(job, opts, None)

    assert len(paths) == 1
    assert paths[0].suffix == ".png"
    assert paths[0].read_bytes() == b"PNG!"


def test_download_ytdlp_retries_hls_with_ffmpeg(tmp_path: Path) -> None:
    url = "https://cdn.example.com/live/master.m3u8"
    opts = downloader.DownloadOptions(url=url, out_dir=tmp_path, direct=True, metadata=False)
    out_file = tmp_path / "video.mp4"
    calls: list[bool] = []

    class FakeYDL:
        def __init__(self, o: dict) -> None:
            self.o = o
            self.params = o

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def add_post_processor(self, *_args, **_kwargs) -> None:
            pass

        def extract_info(self, *_args, **_kwargs):
            prefer_ffmpeg = not self.o.get("hls_prefer_native", True)
            calls.append(prefer_ffmpeg)
            if not prefer_ffmpeg:
                raise downloader.DownloadError("ERROR: HLS fragment 1 failed")
            out_file.write_bytes(b"mp4")
            return {"requested_downloads": [{"filepath": str(out_file)}]}

    job = Job("download", "hls", lambda _j: tmp_path)
    with patch("yt_dlp.YoutubeDL", FakeYDL):
        paths = downloader._download_ytdlp(job, opts, Path("ffmpeg.exe"), (0.0, 1.0))

    assert calls == [False, True]
    assert paths == [out_file]


def test_job_update_throttles_progress_but_not_status() -> None:
    emitted: list[tuple[str, float]] = []
    job = Job("download", "t", lambda _j: None)
    job._notify = lambda j: emitted.append((j.status, j.progress))

    job.update(status="running", message="Baixando")
    job.update(progress=0.1, speed="1 MB/s")
    job.update(progress=0.2, speed="2 MB/s")
    job.update(progress=0.3, speed="3 MB/s")
    job.update(progress=1.0, speed="4 MB/s")
    job.update(status="done")

    assert emitted[0] == ("running", 0.0)
    assert ("running", 1.0) in emitted
    assert emitted[-1] == ("done", 1.0)
    assert len(emitted) <= 4


def test_cookie_header_for_reads_netscape_cookies(tmp_path: Path) -> None:
    cfile = tmp_path / "cookies.txt"
    cfile.write_text(
        "# Netscape HTTP Cookie File\n"
        ".example.com\tTRUE\t/\tFALSE\t2147483647\tsession\tabc123\n",
        encoding="utf-8",
    )
    hdr = downloader._cookie_header_for("https://cdn.example.com/stream.m3u8", str(cfile))
    assert "session=abc123" in hdr
    assert downloader._cookie_header_for("https://other.org/v.m3u8", str(cfile)) == ""
