"""Security and functional tests for core.updater and scripts.sign_release."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import threading
from pathlib import Path

import pytest
from Cryptodome.PublicKey import ECC
from Cryptodome.Signature import eddsa

from iris_transcode.core import updater


def _make_keypair() -> tuple[ECC.EccKey, str]:
    priv = ECC.generate(curve="Ed25519")
    pub_pem = priv.public_key().export_key(format="PEM")
    return priv, pub_pem


def _sign_manifest(manifest: dict, priv: ECC.EccKey) -> tuple[bytes, bytes]:
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    sig = eddsa.new(priv, "rfc8032").sign(raw)
    return raw, (base64.b64encode(sig).decode("ascii") + "\n").encode("utf-8")


# ----------------------------------------------------------------- SemVer -- #
def test_semver_comparison() -> None:
    assert updater.parse_version("v1.0.4") == (1, 0, 4)
    assert updater.is_newer("v1.10.0", "1.2.0")
    assert updater.is_newer("1.0.5", "1.0.4")
    assert not updater.is_newer("1.0.4", "1.0.4")
    assert not updater.is_newer("1.0.3", "1.0.4")
    with pytest.raises(updater.UpdateError):
        updater.parse_version("1.0.4-beta1")
    with pytest.raises(updater.UpdateError):
        updater.parse_version("latest")


# -------------------------------------------------------------------- URL -- #
def test_validate_url_allowlist() -> None:
    ok = updater.validate_url("https://api.github.com/repos/giutr909/Iris-Transcode/releases/latest")
    assert ok.startswith("https://api.github.com/")
    rel = updater.validate_url(
        "https://github.com/giutr909/Iris-Transcode/releases/tag/v1.0.5",
        require_release_page=True,
    )
    assert "v1.0.5" in rel

    for bad in (
        "http://github.com/giutr909/Iris-Transcode/releases/latest",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://github.com.evil.com/release.exe",
        "https://user:pass@github.com/giutr909/Iris-Transcode",
        "https://evil.example.com/payload.exe",
    ):
        with pytest.raises(updater.UpdateSecurityError):
            updater.validate_url(bad)

    with pytest.raises(updater.UpdateSecurityError):
        updater.validate_url("https://github.com/other/repo/releases/tag/v1.0.5", require_release_page=True)


# ------------------------------------------------------------ Ed25519 sig -- #
def test_verify_manifest_signature_valid_and_tampered() -> None:
    priv, pub_pem = _make_keypair()
    manifest = {
        "schema": 1,
        "repo": updater.GITHUB_REPO,
        "version": "1.0.5",
        "files": {"IrisTranscode-1.0.5-windows-x64-setup.exe": {"sha256": "a" * 64, "size": 123}},
    }
    raw, sig = _sign_manifest(manifest, priv)
    parsed = updater.verify_manifest_signature(raw, sig, public_key_pem=pub_pem)
    assert parsed["version"] == "1.0.5"

    # Fail-closed when public key is empty
    with pytest.raises(updater.UpdateSecurityError):
        updater.verify_manifest_signature(raw, sig, public_key_pem="")

    # 1-byte modification in manifest
    tampered = bytearray(raw)
    tampered[0] ^= 0x01
    with pytest.raises(updater.UpdateSecurityError):
        updater.verify_manifest_signature(bytes(tampered), sig, public_key_pem=pub_pem)

    # Wrong signature
    bad_sig = base64.b64encode(b"\x00" * 64)
    with pytest.raises(updater.UpdateSecurityError):
        updater.verify_manifest_signature(raw, bad_sig, public_key_pem=pub_pem)

    # Wrong public key
    _, other_pub = _make_keypair()
    with pytest.raises(updater.UpdateSecurityError):
        updater.verify_manifest_signature(raw, sig, public_key_pem=other_pub)

    # Wrong repo / schema
    for mutated in (
        {**manifest, "repo": "attacker/fake"},
        {**manifest, "schema": 99},
    ):
        m_raw, m_sig = _sign_manifest(mutated, priv)
        with pytest.raises(updater.UpdateSecurityError):
            updater.verify_manifest_signature(m_raw, m_sig, public_key_pem=pub_pem)


# ----------------------------------------------------------- asset select -- #
def test_select_asset_matches_signed_manifest() -> None:
    files = {
        "IrisTranscode-1.0.5-windows-x64-setup.exe": {"sha256": "1" * 64, "size": 1000},
        "IrisTranscode-1.0.5-windows-x64.zip": {"sha256": "2" * 64, "size": 900},
        "IrisTranscode-1.0.5-linux-x64.tar.gz": {"sha256": "3" * 64, "size": 800},
    }
    assets = [
        {"name": "IrisTranscode-1.0.5-windows-x64.zip", "browser_download_url": "https://github.com/giutr909/Iris-Transcode/releases/download/v1.0.5/IrisTranscode-1.0.5-windows-x64.zip"},
        {"name": "IrisTranscode-1.0.5-windows-x64-setup.exe", "browser_download_url": "https://github.com/giutr909/Iris-Transcode/releases/download/v1.0.5/IrisTranscode-1.0.5-windows-x64-setup.exe"},
        {"name": "IrisTranscode-1.0.5-linux-x64.tar.gz", "browser_download_url": "https://github.com/giutr909/Iris-Transcode/releases/download/v1.0.5/IrisTranscode-1.0.5-linux-x64.tar.gz"},
        {"name": "unsigned-malware.exe", "browser_download_url": "https://github.com/giutr909/Iris-Transcode/releases/download/v1.0.5/unsigned-malware.exe"},
    ]
    win = updater.select_asset(files, assets, plat="win32", arch="AMD64")
    assert win is not None and win[0].endswith("-setup.exe")

    lin = updater.select_asset(files, assets, plat="linux", arch="x86_64")
    assert lin is not None and lin[0].endswith("-linux-x64.tar.gz")


# ------------------------------------------------------ download & sha256 -- #
class _FakeResp(io.BytesIO):
    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def test_download_and_verify_integrity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = b"IrisTranscodeInstallerBytes" * 100
    expected_hash = hashlib.sha256(payload).hexdigest()
    info = updater.UpdateInfo(
        version="1.0.5",
        current_version="1.0.4",
        release_url="https://github.com/giutr909/Iris-Transcode/releases/tag/v1.0.5",
        notes="Release notes",
        asset_name="IrisTranscode-1.0.5-windows-x64-setup.exe",
        asset_url="https://objects.githubusercontent.com/test/setup.exe",
        expected_sha256=expected_hash,
        expected_size=len(payload),
    )

    # Valid download
    monkeypatch.setattr(updater, "_open_url", lambda _url, **_kw: _FakeResp(payload))
    seen: list[tuple[int, int]] = []
    out = updater.download_and_verify(info, tmp_path, on_progress=lambda g, t: seen.append((g, t)))
    assert out == (tmp_path / info.asset_name).resolve()
    assert out.read_bytes() == payload
    assert seen and seen[-1] == (len(payload), len(payload))
    assert not (tmp_path / f"{info.asset_name}.part").exists()

    # Tampered payload -> UpdateSecurityError + .part removed
    tampered = b"X" + payload[1:]
    monkeypatch.setattr(updater, "_open_url", lambda _url, **_kw: _FakeResp(tampered))
    with pytest.raises(updater.UpdateSecurityError):
        updater.download_and_verify(info, tmp_path)
    assert not (tmp_path / f"{info.asset_name}.part").exists()

    # Wrong size -> UpdateSecurityError + .part removed
    monkeypatch.setattr(updater, "_open_url", lambda _url, **_kw: _FakeResp(payload[:-5]))
    with pytest.raises(updater.UpdateSecurityError):
        updater.download_and_verify(info, tmp_path)
    assert not (tmp_path / f"{info.asset_name}.part").exists()

    # Path traversal in asset_name
    bad_info = updater.UpdateInfo(**{**info.__dict__, "asset_name": "../evil.exe"})
    with pytest.raises(updater.UpdateSecurityError):
        updater.download_and_verify(bad_info, tmp_path)

    # Cancelled download cleans .part
    ev = threading.Event()
    ev.set()
    monkeypatch.setattr(updater, "_open_url", lambda _url, **_kw: _FakeResp(payload))
    with pytest.raises(updater.UpdateCancelled):
        updater.download_and_verify(info, tmp_path, cancel=ev)
    assert not (tmp_path / f"{info.asset_name}.part").exists()


# -------------------------------------------------------- sign_release.py -- #
def test_sign_release_tool_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "sign_release.py"
    spec = importlib.util.spec_from_file_location("sign_release", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "_read_embedded_pubkey", lambda: "")

    # Refuse saving private key inside git repo
    with pytest.raises(SystemExit):
        mod.init_signing_key(Path(__file__).resolve().parent / "bad_key.pem", passphrase="strong-passphrase-123")

    key_file = tmp_path / "keys" / "release_private.pem"
    _, pub_pem = mod.init_signing_key(key_file, write_pubkey=False, passphrase="strong-passphrase-123")
    assert key_file.is_file()

    rel_dir = tmp_path / "release"
    rel_dir.mkdir()
    installer = rel_dir / "IrisTranscode-1.0.5-windows-x64-setup.exe"
    installer.write_bytes(b"binary-content-123456")

    manifest_path, sig_path = mod.sign_release_files(
        "1.0.5", [installer], key_path=key_file, passphrase="strong-passphrase-123"
    )
    parsed = updater.verify_manifest_signature(
        manifest_path.read_bytes(), sig_path.read_bytes(), public_key_pem=pub_pem
    )
    assert parsed["version"] == "1.0.5"
    assert installer.name in parsed["files"]

    verified = mod.verify_release_dir(rel_dir, pubkey_pem=pub_pem)
    assert verified["version"] == "1.0.5"
