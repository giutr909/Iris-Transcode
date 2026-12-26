"""Tests for security hardening: FFmpeg header sanitization, log redaction, XML size limit."""

from __future__ import annotations

from pathlib import Path

import pytest

from iris_transcode.core import downloader, errorlog, presetio


def test_sanitize_ffmpeg_headers_strips_crlf_and_invalid_names() -> None:
    raw = {
        "Referer": "https://example.com/\r\nX-Injected: evil",
        "Bad Header": "val",
        "Bad\nName": "val",
        "Cookie": "a=1; b=2\n",
    }
    blob = downloader._sanitize_ffmpeg_headers(raw)
    assert blob == "Referer: https://example.com/X-Injected: evil\r\nCookie: a=1; b=2\r\n"


def test_errorlog_redacts_credentials_and_tokens() -> None:
    url = "https://user:supersecret@example.com/watch?v=abc123&token=SECRET999&sig=XYZ"
    masked = errorlog.redact_sensitive(url)
    assert "supersecret" not in masked
    assert "SECRET999" not in masked
    assert "XYZ" not in masked
    assert "v=abc123" in masked
    assert "https://***:***@example.com/watch?v=abc123&token=***&sig=***" == masked


def test_presetio_rejects_oversized_xml(tmp_path: Path) -> None:
    big = tmp_path / "huge.xml"
    big.write_bytes(b"a" * (presetio.MAX_PRESET_FILE_BYTES + 1))
    with pytest.raises(presetio.PresetFileError, match="2 MB"):
        presetio.import_presets(big)
