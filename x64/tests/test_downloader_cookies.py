"""Tests for browser-cookie discovery, caching fallback, and error classification."""

from __future__ import annotations

import os
import time
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from unittest.mock import patch

import pytest

from iris_transcode.core import downloader, errors


def test_error_catalog_classifies_cookie_failures() -> None:
    assert errors.classify_text("Could not copy Chrome cookie database", "download").code == "DL-117"
    assert errors.classify_text("Failed to decrypt with DPAPI", "download").code == "DL-118"
    assert (
        errors.classify_text(
            'could not find opera cookies database in "C:\\Users\\u\\AppData\\Roaming\\Opera Software\\Opera Stable"',
            "download",
        ).code
        == "DL-119"
    )


def test_browser_profile_dir_picks_newest_opera_variant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if os.name != "nt":
        pytest.skip("Windows-specific Opera Software path")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    opera_root = tmp_path / "Opera Software"
    stable = opera_root / "Opera Stable" / "Network"
    air = opera_root / "Opera Air Stable" / "Network"
    stable.mkdir(parents=True)
    air.mkdir(parents=True)
    db_stable = stable / "Cookies"
    db_air = air / "Cookies"
    db_stable.write_bytes(b"old")
    db_air.write_bytes(b"new")
    os.utime(db_stable, (1000, 1000))
    os.utime(db_air, (2000, 2000))

    assert downloader._browser_profile_dir("opera") == str(opera_root / "Opera Air Stable")
    assert downloader._browser_profile_dir("chrome") is None


def test_browser_cookie_file_falls_back_to_stale_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "data_dir", lambda: tmp_path)
    cache = tmp_path / "cookies-opera.txt"
    cache.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    old = time.time() - downloader._COOKIE_TTL - 60
    os.utime(cache, (old, old))

    with patch("yt_dlp.cookies.extract_cookies_from_browser", side_effect=PermissionError("Could not copy Chrome cookie database")):
        path, err = downloader._browser_cookie_file("opera")

    assert path == cache
    assert err == ""


def test_browser_cookie_file_success_writes_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "data_dir", lambda: tmp_path)
    jar = MozillaCookieJar()

    with (
        patch.object(downloader, "_browser_profile_dir", return_value="C:/Opera Air Stable"),
        patch("yt_dlp.cookies.extract_cookies_from_browser", return_value=jar) as mock_extract,
    ):
        path, err = downloader._browser_cookie_file("opera")

    assert path == tmp_path / "cookies-opera.txt"
    assert path.is_file()
    assert err == ""
    mock_extract.assert_called_once_with("opera", profile="C:/Opera Air Stable")


def test_ydl_options_omits_cookiesfrombrowser_when_extraction_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "data_dir", lambda: tmp_path)
    opts = downloader.DownloadOptions(url="https://example.com/v", out_dir=tmp_path, cookies_browser="opera")

    with patch("yt_dlp.cookies.extract_cookies_from_browser", side_effect=FileNotFoundError("could not find opera cookies database in X")):
        ydl_opts = downloader.ydl_options(opts, None)

    assert "cookiesfrombrowser" not in ydl_opts
    assert "cookiefile" not in ydl_opts


def test_fetch_info_succeeds_on_public_url_when_cookies_fail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "data_dir", lambda: tmp_path)
    opts = downloader.DownloadOptions(url="https://example.com/v", out_dir=tmp_path, cookies_browser="opera")
    fake_info = {"title": "Public Video", "formats": [{"format_id": "18", "height": 360, "vcodec": "avc1"}]}

    class FakeYDL:
        def __init__(self, o: dict) -> None:
            self.o = o

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def extract_info(self, url: str, download: bool = False):
            assert "cookiesfrombrowser" not in self.o
            return fake_info

    with (
        patch("yt_dlp.cookies.extract_cookies_from_browser", side_effect=FileNotFoundError("could not find opera cookies database in X")),
        patch("yt_dlp.YoutubeDL", FakeYDL),
    ):
        res = downloader.fetch_info(opts)

    assert res["title"] == "Public Video"


def test_fetch_info_reports_cookie_error_when_site_requires_login(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "data_dir", lambda: tmp_path)
    opts = downloader.DownloadOptions(url="https://www.instagram.com/user/", out_dir=tmp_path, cookies_browser="opera")

    class FakeYDL:
        def __init__(self, o: dict) -> None:
            self.o = o

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def extract_info(self, url: str, download: bool = False):
            raise downloader.DownloadError("ERROR: [Instagram] user: You need to log in to access this content.")

    with (
        patch("yt_dlp.cookies.extract_cookies_from_browser", side_effect=PermissionError("Could not copy Chrome cookie database")),
        patch("yt_dlp.YoutubeDL", FakeYDL),
    ):
        with pytest.raises(downloader.DownloadFailure) as exc_info:
            downloader.fetch_info(opts)

    assert exc_info.value.info.code == "DL-117"
