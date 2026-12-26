"""Tests for security hardening: FFmpeg header sanitization, log redaction, XML size limit, filename/thumb bounds."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from iris_transcode.core import downloader, errorlog, jobs, presetio
from iris_transcode.ui.download_page import DownloadPage


def test_sanitize_ffmpeg_headers_strips_crlf_and_invalid_names() -> None:
    raw = {
        "Referer": "https://example.com/\r\nX-Injected: evil",
        "Bad Header": "val",
        "Bad\nName": "val",
        "Cookie": "a=1; b=2\n",
    }
    blob = downloader._sanitize_ffmpeg_headers(raw)
    assert blob == "Referer: https://example.com/X-Injected: evil\r\nCookie: a=1; b=2\r\n"


def test_errorlog_redacts_credentials_and_tokens_including_job_title() -> None:
    url = "https://user:supersecret@example.com/watch?v=abc123&token=SECRET999&sig=XYZ"
    masked = errorlog.redact_sensitive(url)
    assert "supersecret" not in masked
    assert "SECRET999" not in masked
    assert "XYZ" not in masked
    assert "v=abc123" in masked
    assert "https://***:***@example.com/watch?v=abc123&token=***&sig=***" == masked

    job = jobs.Job(kind="download", title=url, run=lambda _j: None, source=url)
    entry = errorlog.format_entry(job)
    assert "supersecret" not in entry
    assert "SECRET999" not in entry
    assert "XYZ" not in entry


def test_presetio_rejects_oversized_xml(tmp_path: Path) -> None:
    big = tmp_path / "huge.xml"
    big.write_bytes(b"a" * (presetio.MAX_PRESET_FILE_BYTES + 1))
    with pytest.raises(presetio.PresetFileError, match="2 MB"):
        presetio.import_presets(big)


def test_ydl_options_sanitizes_backslash_and_env_chars(tmp_path: Path) -> None:
    opts = downloader.DownloadOptions(
        url="https://example.com/video",
        out_dir=tmp_path,
        filename=r"..\..\evil$HOME~test",
        direct=True,
    )
    ydl_opts = downloader.ydl_options(opts, None)
    rel = Path(ydl_opts["outtmpl"]).relative_to(tmp_path)
    assert len(rel.parts) == 1
    assert "\\" not in str(rel)
    assert "/" not in str(rel)
    assert "$" not in str(rel)
    assert "~" not in str(rel)


def test_fetch_thumb_bytes_rejects_non_http_and_oversized(monkeypatch: pytest.MonkeyPatch) -> None:
    assert DownloadPage._fetch_thumb_bytes("file:///etc/passwd") is None
    assert DownloadPage._fetch_thumb_bytes("javascript:alert(1)") is None

    class _FakeResp(io.BytesIO):
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *_args: object) -> None:
            self.close()

    class _FakeOpener:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def open(self, _req, timeout=15):  # noqa: ANN001, ANN202
            return _FakeResp(self._payload)

    monkeypatch.setattr("urllib.request.build_opener", lambda *_a: _FakeOpener(b"x" * 200))
    assert DownloadPage._fetch_thumb_bytes("https://example.com/t.jpg", max_bytes=100) is None
    assert DownloadPage._fetch_thumb_bytes("https://example.com/t.jpg", max_bytes=500) == b"x" * 200
