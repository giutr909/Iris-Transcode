"""Secure GitHub Releases updater with Ed25519 manifest verification and SHA-256 asset checking."""

from __future__ import annotations

import base64
import binascii
import fnmatch
import hashlib
import hmac
import json
import os
import platform
import re
import ssl
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import certifi
from Cryptodome.PublicKey import ECC
from Cryptodome.Signature import eddsa

from .. import __version__
from .paths import data_dir

GITHUB_REPO = "giutr909/Iris-Transcode"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASE_URL_PREFIX = f"https://github.com/{GITHUB_REPO}/releases/"
ALLOWED_HOSTS = frozenset({
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})

MANIFEST_NAME = "SHA256SUMS.json"
SIGNATURE_NAME = "SHA256SUMS.json.sig"

MAX_API_BYTES = 512 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_SIG_BYTES = 4 * 1024
MAX_ASSET_BYTES = 600 * 1024 * 1024
MAX_REDIRECTS = 5
CHUNK_SIZE = 64 * 1024

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# Public Ed25519 key (PEM, SubjectPublicKeyInfo).
# Populated by `python scripts/sign_release.py init --write-pubkey`.
# NEVER put a private key, password, or GitHub token here.
RELEASE_PUBLIC_KEY_PEM = """
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAoCmvdW4USq810BlTnYbzMlNL+EQjSmT9HUqnKIdttKk=
-----END PUBLIC KEY-----
"""


class UpdateError(Exception):
    """Base error for update checks and downloads."""


class UpdateSecurityError(UpdateError):
    """Raised when cryptographic verification, URL allowlist, or integrity checks fail."""


class UpdateCancelled(UpdateError):
    """Raised when a download is cancelled by the user."""


@dataclass(frozen=True)
class UpdateInfo:
    """Verified metadata about an available update."""

    version: str
    current_version: str
    release_url: str
    notes: str
    asset_name: str
    asset_url: str
    expected_sha256: str
    expected_size: int
    verified: bool = True


def parse_version(tag: str) -> tuple[int, int, int]:
    """Parse strict SemVer ``MAJOR.MINOR.PATCH`` (optional leading ``v``)."""
    m = _SEMVER_RE.fullmatch((tag or "").strip())
    if not m:
        raise UpdateError(f"Versão inválida: {tag!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_newer(remote: str, current: str) -> bool:
    """Return True only when ``remote`` is strictly greater than ``current``."""
    return parse_version(remote) > parse_version(current)


def validate_url(url: str, *, require_release_page: bool = False) -> str:
    """Ensure ``url`` uses HTTPS and targets an allowlisted GitHub host."""
    raw = (url or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme != "https":
        raise UpdateSecurityError(f"Esquema de URL não permitido: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise UpdateSecurityError("Credenciais em URL não são permitidas")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise UpdateSecurityError(f"Host não autorizado: {host!r}")
    if require_release_page and not raw.startswith(RELEASE_URL_PREFIX):
        raise UpdateSecurityError(f"URL de release fora do repositório esperado: {raw!r}")
    return raw


def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow redirects only across HTTPS allowlisted hosts, capped at ``MAX_REDIRECTS``."""

    def __init__(self) -> None:
        super().__init__()
        self._hops = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        self._hops += 1
        if self._hops > MAX_REDIRECTS:
            raise UpdateSecurityError("Excesso de redirecionamentos HTTP")
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_url(resolved)
        new_req = super().redirect_request(req, fp, code, msg, headers, resolved)
        if new_req is not None:
            # Strip GitHub API headers if redirected to CDN hosts
            if urllib.parse.urlparse(resolved).hostname != "api.github.com":
                for hdr in ("Accept", "X-GitHub-Api-Version"):
                    new_req.remove_header(hdr)
        return new_req


def _open_url(url: str, *, timeout: float, accept: str | None = None):  # noqa: ANN202
    validate_url(url)
    headers = {"User-Agent": f"Iris-Transcode/{__version__}"}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_ssl_context()),
        _SafeRedirectHandler(),
    )
    return opener.open(req, timeout=timeout)


def _read_bounded(url: str, max_bytes: int, *, timeout: float, accept: str | None = None) -> bytes:
    try:
        with _open_url(url, timeout=timeout, accept=accept) as resp:
            content_len = resp.headers.get("Content-Length")
            if content_len is not None:
                try:
                    if int(content_len) > max_bytes:
                        raise UpdateSecurityError(f"Resposta excede o limite de {max_bytes} bytes")
                except ValueError:
                    pass
            buf = bytearray()
            while True:
                chunk = resp.read(CHUNK_SIZE)
                if not chunk:
                    break
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise UpdateSecurityError(f"Resposta excede o limite de {max_bytes} bytes")
            return bytes(buf)
    except UpdateError:
        raise
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"Erro HTTP {exc.code} ao consultar atualização") from exc
    except (urllib.error.URLError, ssl.SSLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Falha de conexão ao verificar atualizações: {exc}") from exc


def _decode_signature(sig_bytes: bytes) -> bytes:
    raw = sig_bytes.strip()
    if len(raw) == 64:
        return raw
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise UpdateSecurityError("Assinatura do manifesto malformada") from exc
    if len(decoded) != 64:
        raise UpdateSecurityError("Tamanho inválido para assinatura Ed25519")
    return decoded


def verify_manifest_signature(
    manifest_bytes: bytes,
    sig_bytes: bytes,
    public_key_pem: str = RELEASE_PUBLIC_KEY_PEM,
) -> dict:
    """Verify Ed25519 signature over ``manifest_bytes`` and validate manifest schema/repo."""
    pem = (public_key_pem or "").strip()
    if not pem:
        raise UpdateSecurityError(
            "Chave pública de verificação não configurada neste aplicativo (verificação fail-closed)."
        )
    try:
        pub_key = ECC.import_key(pem)
    except (ValueError, TypeError) as exc:
        raise UpdateSecurityError("Chave pública Ed25519 inválida") from exc

    raw_sig = _decode_signature(sig_bytes)
    verifier = eddsa.new(pub_key, "rfc8032")
    try:
        verifier.verify(manifest_bytes, raw_sig)
    except (ValueError, TypeError) as exc:
        raise UpdateSecurityError("Assinatura Ed25519 do manifesto de release inválida") from exc

    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateSecurityError("Manifesto assinado não é um JSON válido") from exc

    if not isinstance(manifest, dict):
        raise UpdateSecurityError("Formato inválido do manifesto assinado")
    if manifest.get("schema") != 1:
        raise UpdateSecurityError(f"Versão de schema não suportada: {manifest.get('schema')!r}")
    if manifest.get("repo") != GITHUB_REPO:
        raise UpdateSecurityError(f"Manifesto pertence a outro repositório: {manifest.get('repo')!r}")
    version = manifest.get("version")
    if not isinstance(version, str):
        raise UpdateSecurityError("Campo 'version' ausente no manifesto")
    parse_version(version)
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise UpdateSecurityError("Campo 'files' ausente no manifesto")
    return manifest


def _asset_patterns(plat: str | None = None, arch: str | None = None) -> list[str]:
    p = sys.platform if plat is None else plat
    machine = (platform.machine() if arch is None else arch).lower()
    is_arm64 = machine in ("arm64", "aarch64")
    if p == "win32":
        return [
            "IrisTranscode-*-windows-x64-setup.exe",
            "IrisTranscode-*-windows-x64.zip",
        ]
    if p == "darwin":
        mac_arch = "arm64" if is_arm64 else "x64"
        return [f"IrisTranscode-*-macos-{mac_arch}.dmg"]
    deb_arch = "arm64" if is_arm64 else "amd64"
    tar_arch = "arm64" if is_arm64 else "x64"
    deb_pattern = f"iris-transcode_*_{deb_arch}.deb"
    tar_pattern = f"IrisTranscode-*-linux-{tar_arch}.tar.gz"
    if p == sys.platform and Path("/usr/bin/dpkg").exists():
        return [deb_pattern, tar_pattern]
    return [tar_pattern, deb_pattern]


def select_asset(
    files: dict,
    assets: list[dict],
    *,
    plat: str | None = None,
    arch: str | None = None,
) -> tuple[str, str, str, int] | None:
    """Choose the best signed installer/archive for this OS/architecture."""
    by_name: dict[str, dict] = {}
    for item in assets:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            by_name[item["name"]] = item

    for pattern in _asset_patterns(plat=plat, arch=arch):
        for name, meta in files.items():
            if not isinstance(name, str) or not _SAFE_NAME_RE.fullmatch(name):
                continue
            if not fnmatch.fnmatch(name, pattern):
                continue
            api_asset = by_name.get(name)
            if not api_asset or not isinstance(meta, dict):
                continue
            sha = str(meta.get("sha256", "")).lower()
            size = meta.get("size")
            if not _SHA256_RE.fullmatch(sha) or not isinstance(size, int) or size <= 0 or size > MAX_ASSET_BYTES:
                continue
            url = validate_url(str(api_asset.get("browser_download_url", "")))
            return name, url, sha, size
    return None


def check_for_update(
    current_version: str = __version__,
    *,
    public_key_pem: str = RELEASE_PUBLIC_KEY_PEM,
    timeout: float = 10.0,
) -> UpdateInfo | None:
    """Query GitHub latest release, verify Ed25519 signature, and return UpdateInfo if newer."""
    if not (public_key_pem or "").strip():
        raise UpdateSecurityError(
            "Chave pública de verificação não configurada neste aplicativo (verificação fail-closed)."
        )

    raw_release = _read_bounded(
        RELEASES_API_URL,
        MAX_API_BYTES,
        timeout=timeout,
        accept="application/vnd.github+json",
    )
    try:
        release = json.loads(raw_release.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("Resposta inválida da API do GitHub") from exc

    if not isinstance(release, dict):
        raise UpdateError("Resposta inesperada da API do GitHub")
    if release.get("draft") or release.get("prerelease"):
        return None

    tag = str(release.get("tag_name") or "").strip()
    remote_ver = tag.lstrip("v")
    if not is_newer(remote_ver, current_version):
        return None

    release_url = validate_url(str(release.get("html_url") or ""), require_release_page=True)
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise UpdateSecurityError("Release sem lista de assets")

    by_name = {
        a.get("name"): a
        for a in assets
        if isinstance(a, dict) and isinstance(a.get("name"), str)
    }
    manifest_asset = by_name.get(MANIFEST_NAME)
    sig_asset = by_name.get(SIGNATURE_NAME)
    if not manifest_asset or not sig_asset:
        raise UpdateSecurityError(
            f"Release {tag} não contém os arquivos de assinatura ({MANIFEST_NAME} / {SIGNATURE_NAME})"
        )

    manifest_url = validate_url(str(manifest_asset.get("browser_download_url") or ""))
    sig_url = validate_url(str(sig_asset.get("browser_download_url") or ""))
    manifest_bytes = _read_bounded(manifest_url, MAX_MANIFEST_BYTES, timeout=timeout)
    sig_bytes = _read_bounded(sig_url, MAX_SIG_BYTES, timeout=timeout)

    manifest = verify_manifest_signature(manifest_bytes, sig_bytes, public_key_pem=public_key_pem)
    if parse_version(manifest["version"]) != parse_version(remote_ver):
        raise UpdateSecurityError(
            f"Versão do manifesto ({manifest['version']}) diverge da tag do release ({remote_ver})"
        )

    chosen = select_asset(manifest["files"], assets)
    if chosen is not None:
        asset_name, asset_url, expected_sha256, expected_size = chosen
    else:
        asset_name, asset_url, expected_sha256, expected_size = "", "", "", 0

    return UpdateInfo(
        version=remote_ver,
        current_version=current_version.lstrip("v"),
        release_url=release_url,
        notes=str(release.get("body") or ""),
        asset_name=asset_name,
        asset_url=asset_url,
        expected_sha256=expected_sha256,
        expected_size=expected_size,
        verified=True,
    )


def download_and_verify(
    info: UpdateInfo,
    dest_dir: Path | None = None,
    *,
    on_progress: Callable[[int, int], None] | None = None,
    cancel: threading.Event | None = None,
    timeout: float = 30.0,
) -> Path:
    """Download ``info.asset_url`` into ``dest_dir``, verify size and SHA-256, and atomically rename."""
    if not info.asset_name or not info.asset_url or not _SHA256_RE.fullmatch(info.expected_sha256):
        raise UpdateSecurityError("Metadados do arquivo de atualização ausentes ou inválidos")
    if not _SAFE_NAME_RE.fullmatch(info.asset_name):
        raise UpdateSecurityError(f"Nome de arquivo inválido: {info.asset_name!r}")
    if info.expected_size <= 0 or info.expected_size > MAX_ASSET_BYTES:
        raise UpdateSecurityError(f"Tamanho esperado inválido: {info.expected_size}")

    validate_url(info.asset_url)
    target_dir = Path(dest_dir) if dest_dir is not None else (data_dir() / "updates")
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = (target_dir / info.asset_name).resolve()
    if final_path.parent != target_dir.resolve():
        raise UpdateSecurityError("Caminho de destino inválido")
    part_path = target_dir / f"{info.asset_name}.part"

    if part_path.exists():
        part_path.unlink(missing_ok=True)

    hasher = hashlib.sha256()
    got = 0
    try:
        with _open_url(info.asset_url, timeout=timeout) as resp, open(part_path, "wb") as out:
            while True:
                if cancel is not None and cancel.is_set():
                    raise UpdateCancelled("Download cancelado pelo usuário")
                chunk = resp.read(CHUNK_SIZE)
                if not chunk:
                    break
                got += len(chunk)
                if got > info.expected_size:
                    raise UpdateSecurityError("Arquivo baixado excede o tamanho esperado no manifesto")
                hasher.update(chunk)
                out.write(chunk)
                if on_progress is not None:
                    on_progress(got, info.expected_size)

        if got != info.expected_size:
            raise UpdateSecurityError(
                f"Tamanho do arquivo baixado ({got} bytes) difere do esperado ({info.expected_size} bytes)"
            )
        actual_sha256 = hasher.hexdigest().lower()
        if not hmac.compare_digest(actual_sha256, info.expected_sha256.lower()):
            raise UpdateSecurityError("Falha na verificação SHA-256: o arquivo foi corrompido ou adulterado")

        os.replace(part_path, final_path)
        return final_path
    except BaseException:
        part_path.unlink(missing_ok=True)
        raise
