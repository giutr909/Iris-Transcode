"""Offline release signing tool for Iris Transcode (Ed25519 + SHA-256).

Usage:
    python scripts/sign_release.py init --write-pubkey
    python scripts/sign_release.py sign --version 1.0.5 release/*
    python scripts/sign_release.py verify release/
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
from pathlib import Path

from Cryptodome.PublicKey import ECC
from Cryptodome.Signature import eddsa

REPO_ROOT = Path(__file__).resolve().parents[2]
UPDATER_FILES = (
    REPO_ROOT / "x64" / "src" / "iris_transcode" / "core" / "updater.py",
    REPO_ROOT / "linux" / "src" / "iris_transcode" / "core" / "updater.py",
)
DEFAULT_KEY_PATH = Path.home() / ".iris-transcode-signing" / "release_private.pem"
GITHUB_REPO = "giutr909/Iris-Transcode"
MANIFEST_NAME = "SHA256SUMS.json"
SIGNATURE_NAME = "SHA256SUMS.json.sig"
MIN_PASSPHRASE_LEN = 12

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_PUBKEY_ASSIGN_RE = re.compile(
    r'RELEASE_PUBLIC_KEY_PEM\s*=\s*(?:"""[\s\S]*?"""|"[^"]*"|\'[^\']*\')'
)


def _is_inside_repo(path: Path) -> bool:
    resolved = path.resolve()
    try:
        resolved.relative_to(REPO_ROOT.resolve())
        return True
    except ValueError:
        pass
    for parent in resolved.parents:
        if (parent / ".git").exists():
            return True
    return False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest().lower()


def _prompt_new_passphrase() -> str:
    p1 = getpass.getpass(f"Nova senha da chave privada (mín. {MIN_PASSPHRASE_LEN} caracteres): ")
    if len(p1) < MIN_PASSPHRASE_LEN:
        raise SystemExit(f"Senha muito curta (mínimo {MIN_PASSPHRASE_LEN} caracteres).")
    p2 = getpass.getpass("Confirme a senha: ")
    if p1 != p2:
        raise SystemExit("As senhas não conferem.")
    return p1


def _write_pubkey_to_updaters(pubkey_pem: str, targets: tuple[Path, ...] = UPDATER_FILES) -> list[Path]:
    updated: list[Path] = []
    block = f'RELEASE_PUBLIC_KEY_PEM = """\n{pubkey_pem.strip()}\n"""'
    for path in targets:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        new_text, count = _PUBKEY_ASSIGN_RE.subn(lambda _m: block, text, count=1)
        if count != 1:
            raise SystemExit(f"Não foi possível localizar RELEASE_PUBLIC_KEY_PEM em {path}")
        path.write_text(new_text, encoding="utf-8")
        updated.append(path)
    return updated


def _read_embedded_pubkey() -> str:
    for path in UPDATER_FILES:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            m = re.search(r'RELEASE_PUBLIC_KEY_PEM\s*=\s*"""([\s\S]*?)"""', text)
            if m:
                return m.group(1).strip()
            m2 = re.search(r'RELEASE_PUBLIC_KEY_PEM\s*=\s*"([^"]*)"', text)
            if m2:
                return m2.group(1).strip()
    return ""


def init_signing_key(
    key_out: Path = DEFAULT_KEY_PATH,
    *,
    write_pubkey: bool = False,
    passphrase: str | None = None,
    updater_targets: tuple[Path, ...] = UPDATER_FILES,
) -> tuple[Path, str]:
    """Generate an encrypted Ed25519 private key outside the repo and return (key_path, pubkey_pem)."""
    if _is_inside_repo(key_out):
        raise SystemExit(
            f"RECUSADO: não salve a chave privada dentro do repositório Git ({key_out}). "
            f"Use um caminho externo como {DEFAULT_KEY_PATH}."
        )
    if key_out.exists():
        raise SystemExit(f"Chave já existe em {key_out}. Remova ou escolha outro caminho se quiser substituir.")

    secret = passphrase if passphrase is not None else _prompt_new_passphrase()
    if len(secret) < MIN_PASSPHRASE_LEN:
        raise SystemExit(f"Senha muito curta (mínimo {MIN_PASSPHRASE_LEN} caracteres).")

    key = ECC.generate(curve="Ed25519")
    private_pem = key.export_key(
        format="PEM",
        use_pkcs8=True,
        passphrase=secret,
        protection="PBKDF2WithHMAC-SHA512AndAES256-CBC",
    )
    pubkey_pem = key.public_key().export_key(format="PEM").strip()

    key_out.parent.mkdir(parents=True, exist_ok=True)
    key_out.write_text(private_pem + "\n", encoding="utf-8")
    if os.name != "nt":
        os.chmod(key_out, 0o600)

    if write_pubkey:
        _write_pubkey_to_updaters(pubkey_pem, targets=updater_targets)

    return key_out, pubkey_pem


def _collect_release_files(inputs: list[Path]) -> list[Path]:
    files: list[Path] = []
    for item in inputs:
        if item.is_dir():
            for child in sorted(item.iterdir()):
                if child.is_file() and child.name not in (MANIFEST_NAME, SIGNATURE_NAME):
                    files.append(child)
        elif item.is_file() and item.name not in (MANIFEST_NAME, SIGNATURE_NAME):
            files.append(item)
    if not files:
        raise SystemExit("Nenhum arquivo de release encontrado para assinar.")
    return files


def sign_release_files(
    version: str,
    inputs: list[Path],
    *,
    key_path: Path = DEFAULT_KEY_PATH,
    out_dir: Path | None = None,
    passphrase: str | None = None,
) -> tuple[Path, Path]:
    """Create canonical SHA256SUMS.json and Ed25519 SHA256SUMS.json.sig for ``inputs``."""
    m = _SEMVER_RE.fullmatch(version.strip())
    if not m:
        raise SystemExit(f"Versão inválida (esperado X.Y.Z): {version!r}")
    norm_version = f"{int(m.group(1))}.{int(m.group(2))}.{int(m.group(3))}"

    if not key_path.is_file():
        raise SystemExit(f"Chave privada não encontrada em {key_path}. Rode `init` primeiro.")

    files = _collect_release_files(inputs)
    target_dir = out_dir or files[0].parent
    target_dir.mkdir(parents=True, exist_ok=True)

    secret = passphrase if passphrase is not None else getpass.getpass("Senha da chave privada: ")
    try:
        priv_key = ECC.import_key(key_path.read_text(encoding="utf-8"), passphrase=secret)
    except (ValueError, TypeError) as exc:
        raise SystemExit(f"Falha ao abrir a chave privada (senha incorreta ou arquivo inválido): {exc}") from exc

    manifest = {
        "schema": 1,
        "repo": GITHUB_REPO,
        "version": norm_version,
        "files": {
            f.name: {
                "sha256": _sha256_file(f),
                "size": f.stat().st_size,
            }
            for f in files
        },
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    sig_raw = eddsa.new(priv_key, "rfc8032").sign(manifest_bytes)
    sig_b64 = base64.b64encode(sig_raw).decode("ascii") + "\n"

    manifest_path = target_dir / MANIFEST_NAME
    sig_path = target_dir / SIGNATURE_NAME
    manifest_path.write_bytes(manifest_bytes)
    sig_path.write_text(sig_b64, encoding="utf-8")

    # Self-verify immediately
    eddsa.new(priv_key.public_key(), "rfc8032").verify(manifest_bytes, sig_raw)
    embedded = _read_embedded_pubkey()
    if embedded:
        emb_key = ECC.import_key(embedded)
        try:
            eddsa.new(emb_key, "rfc8032").verify(manifest_bytes, sig_raw)
        except ValueError as exc:
            raise SystemExit(
                "ATENÇÃO: a assinatura foi criada, mas NÃO corresponde à chave pública embutida em updater.py!"
            ) from exc

    return manifest_path, sig_path


def verify_release_dir(directory: Path, *, pubkey_pem: str | None = None) -> dict:
    """Verify SHA256SUMS.json, SHA256SUMS.json.sig, and all listed files in ``directory``."""
    pem = (pubkey_pem or _read_embedded_pubkey()).strip()
    if not pem:
        raise SystemExit("Chave pública não configurada. Passe --pubkey ou rode `init --write-pubkey`.")
    manifest_path = directory / MANIFEST_NAME
    sig_path = directory / SIGNATURE_NAME
    if not manifest_path.is_file() or not sig_path.is_file():
        raise SystemExit(f"{MANIFEST_NAME} ou {SIGNATURE_NAME} não encontrado em {directory}")

    manifest_bytes = manifest_path.read_bytes()
    sig_raw = base64.b64decode(sig_path.read_text(encoding="utf-8").strip(), validate=True)
    pub_key = ECC.import_key(pem)
    eddsa.new(pub_key, "rfc8032").verify(manifest_bytes, sig_raw)

    manifest = json.loads(manifest_bytes.decode("utf-8"))
    for name, meta in manifest["files"].items():
        fpath = directory / name
        if not fpath.is_file():
            raise SystemExit(f"Arquivo listado no manifesto não encontrado: {fpath}")
        if fpath.stat().st_size != meta["size"]:
            raise SystemExit(f"Tamanho divergente para {name}")
        if not hmac.compare_digest(_sha256_file(fpath), meta["sha256"].lower()):
            raise SystemExit(f"SHA-256 divergente para {name}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="gerar par de chaves Ed25519 offline protegido por senha")
    p_init.add_argument("--key-out", type=Path, default=DEFAULT_KEY_PATH,
                        help=f"onde salvar a chave privada (padrão: {DEFAULT_KEY_PATH})")
    p_init.add_argument("--write-pubkey", action="store_true",
                        help="gravar a chave pública automaticamente em core/updater.py (x64 e linux)")

    p_sign = sub.add_parser("sign", help="gerar SHA256SUMS.json e SHA256SUMS.json.sig")
    p_sign.add_argument("--version", required=True, help="versão do release (ex.: 1.0.5)")
    p_sign.add_argument("--key", type=Path, default=DEFAULT_KEY_PATH,
                        help=f"caminho da chave privada (padrão: {DEFAULT_KEY_PATH})")
    p_sign.add_argument("--out-dir", type=Path, default=None, help="pasta de saída dos arquivos assinados")
    p_sign.add_argument("files", nargs="+", type=Path, help="arquivos ou pastas de release")

    p_ver = sub.add_parser("verify", help="verificar assinatura e hashes de uma pasta de release")
    p_ver.add_argument("dir", type=Path, help="pasta contendo SHA256SUMS.json, .sig e os instaladores")
    p_ver.add_argument("--pubkey", type=Path, default=None, help="arquivo PEM com chave pública (opcional)")

    args = ap.parse_args(argv)
    if args.cmd == "init":
        key_path, pub_pem = init_signing_key(args.key_out, write_pubkey=args.write_pubkey)
        print(f"Chave privada salva com segurança em: {key_path}")
        if args.write_pubkey:
            print("Chave pública gravada em core/updater.py (x64 e linux).")
        else:
            print("\nChave pública (cole em RELEASE_PUBLIC_KEY_PEM):\n" + pub_pem)
        return 0

    if args.cmd == "sign":
        m_path, s_path = sign_release_files(
            args.version, args.files, key_path=args.key, out_dir=args.out_dir
        )
        print(f"Assinado com sucesso:\n  {m_path}\n  {s_path}")
        return 0

    if args.cmd == "verify":
        pem = args.pubkey.read_text(encoding="utf-8") if args.pubkey else None
        manifest = verify_release_dir(args.dir, pubkey_pem=pem)
        print(f"Verificação OK: {manifest['repo']} v{manifest['version']} ({len(manifest['files'])} arquivo(s))")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
