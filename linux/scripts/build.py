"""Build the standalone Iris Transcode app for Linux and its .deb installer (Ubuntu / Debian).

    python scripts/build.py                 # app + bundled FFmpeg/Deno + .tar.gz + .deb
    python scripts/build.py --no-installer  # just the portable folder/archive
    python scripts/build.py --ffmpeg-dir /path/with/ffmpeg   # bundle your own FFmpeg instead of downloading it
    python scripts/build.py --tools-only    # FFmpeg + Deno into ./bin (to run from source)

Run it on the OLDEST distribution you want to support (the binaries need a glibc at least as new as the
build machine's). scripts/docker_build.py does that for you inside an Ubuntu 22.04 container, from Linux,
Windows or macOS.

Outputs (in ./release):
    IrisTranscode-<ver>-linux-<arch>.tar.gz      portable folder (run ./IrisTranscode/IrisTranscode)
    iris-transcode_<ver>_<debarch>.deb           installer: /opt/iris-transcode + menu entry + `iris-transcode`
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from email.utils import formatdate
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
PKG = ROOT / "packaging" / "linux"
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "src" / "iris_transcode" / "__init__.py").read_text()).group(1)

BTBN = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"
DENO = "https://github.com/denoland/deno/releases/latest/download"

MACHINE = platform.machine().lower()
ARCH = "arm64" if MACHINE in ("arm64", "aarch64") else "x64"
DEBARCH = "arm64" if ARCH == "arm64" else "amd64"
APP_ID = "io.github.iristranscode.IrisTranscode"
HICOLOR_SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)

# Runtime libraries the bundled Qt (xcb + wayland platform plugins), OpenGL and D-Bus load from the system.
# Every alternative exists on Ubuntu 22.04+ and Debian 12+; "t64" names are the Ubuntu 24.04+/Debian 13+ ones.
DEPENDS = [
    "libc6 (>= 2.35)",
    "libglib2.0-0t64 | libglib2.0-0",
    "libdbus-1-3",
    "libfontconfig1",
    "libfreetype6",
    "libgl1",
    "libegl1",
    "libopengl0",
    "libxkbcommon0",
    "libxkbcommon-x11-0",
    "libx11-6",
    "libx11-xcb1",
    "libxcb1",
    "libxcb-cursor0",
    "libxcb-glx0",
    "libxcb-icccm4",
    "libxcb-image0",
    "libxcb-keysyms1",
    "libxcb-randr0",
    "libxcb-render0",
    "libxcb-render-util0",
    "libxcb-shape0",
    "libxcb-shm0",
    "libxcb-sync1",
    "libxcb-xfixes0",
    "libxcb-xinerama0",
    "libxcb-xkb1",
    "libxrender1",
    "libsm6",
    "libice6",
    "libwayland-client0",
    "libwayland-cursor0",
    "libwayland-egl1",
    "libwayland-server0",  # bundled libgbm
    "libnss3",  # Playwright's Node driver / browser pipe
]
RECOMMENDS = ["xdg-utils", "ca-certificates", "fonts-dejavu-core"]
SUGGESTS = ["chromium | chromium-browser"]


def log(msg: str) -> None:
    print(f"==> {msg}", flush=True)


# --------------------------------------------------------------------------------------- downloads --
def download(url: str, dest: Path) -> Path:
    log(f"baixando {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "iris-transcode-build"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:  # noqa: S310 - fixed https URLs
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            got += len(chunk)
            if total and sys.stdout.isatty():
                print(f"\r    {got >> 20}/{total >> 20} MB", end="", flush=True)
    if sys.stdout.isatty():
        print()
    return dest


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "iris-transcode-build"})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
        return r.read().decode("utf-8", "replace")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest().lower()


def verify(path: Path, expected: str | None) -> None:
    if not expected:
        raise SystemExit(f"checksum não encontrado para {path.name}")
    if sha256(path) != expected.lower():
        raise SystemExit(f"checksum inválido para {path.name} — download descartado")
    log(f"checksum ok: {path.name}")


def make_executable(p: Path) -> None:
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def fetch_ffmpeg(out: Path, tmp: Path) -> None:
    """Static GPL build (no shared libraries: it runs on any glibc distribution)."""
    archive = f"ffmpeg-master-latest-{'linuxarm64' if ARCH == 'arm64' else 'linux64'}-gpl.tar.xz"
    sums = fetch_text(f"{BTBN}/checksums.sha256")
    expected = next((ln.split()[0] for ln in sums.splitlines() if ln.strip().endswith(archive)), None)
    path = download(f"{BTBN}/{archive}", tmp / archive)
    verify(path, expected)
    extract = tmp / "ffmpeg"
    with tarfile.open(path) as t:
        if hasattr(tarfile, "data_filter"):
            t.extractall(extract, filter="data")
        else:  # pragma: no cover - Python < 3.11.4
            t.extractall(extract)  # noqa: S202
    top = next(extract.iterdir())
    for name in ("ffmpeg", "ffprobe"):
        shutil.copy2(top / "bin" / name, out / name)
        make_executable(out / name)
    lic = top / "LICENSE.txt"
    if lic.is_file():
        shutil.copy2(lic, out / "FFMPEG-LICENSE.txt")


def fetch_deno(out: Path, tmp: Path) -> None:
    target = "aarch64-unknown-linux-gnu" if ARCH == "arm64" else "x86_64-unknown-linux-gnu"
    name = f"deno-{target}.zip"
    m = re.search(r"\b([0-9a-fA-F]{64})\b", fetch_text(f"{DENO}/{name}.sha256sum"))
    path = download(f"{DENO}/{name}", tmp / name)
    verify(path, m.group(1) if m else None)
    with zipfile.ZipFile(path) as z:
        z.extract("deno", out)
    make_executable(out / "deno")


def prepare_tools(args: argparse.Namespace) -> Path:
    """Fill build/tools/linux-<arch> with ffmpeg/ffprobe/deno (cached between builds)."""
    tools = BUILD / "tools" / f"linux-{ARCH}"
    if args.refresh_tools and tools.exists():
        shutil.rmtree(tools)
    tools.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iris-transcode-build-") as t:
        tmp = Path(t)
        if args.ffmpeg_dir:
            src = Path(args.ffmpeg_dir)
            for name in ("ffmpeg", "ffprobe"):
                shutil.copy2(src / name, tools / name)
                make_executable(tools / name)
            log(f"FFmpeg copiado de {src}")
        elif not (tools / "ffmpeg").is_file():
            fetch_ffmpeg(tools, tmp)
        if args.with_deno and not (tools / "deno").is_file():
            fetch_deno(tools, tmp)
    return tools


def wanted_tools(tools: Path, args: argparse.Namespace) -> list[Path]:
    """Files of the tools cache to ship. Deno only on request: yt-dlp uses Playwright's Node.js."""
    return [f for f in tools.iterdir() if args.with_deno or f.name != "deno"]


# ------------------------------------------------------------------------------------------- build --
def run(cmd: list[str], **kw) -> None:
    log(" ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, **kw)  # noqa: S603


def pyinstaller() -> Path:
    if not (ROOT / "packaging" / "icons" / "iris-transcode.png").is_file() or not (ROOT / "src/iris_transcode/assets/icon.png").is_file():
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        run([sys.executable, str(ROOT / "scripts" / "make_icon.py")], env=env)
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
         str(ROOT / "packaging" / "iris-transcode.spec")])
    return DIST / "IrisTranscode"


def install_tools(app: Path, files: list[Path]) -> None:
    dest = app / "bin"
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        shutil.copy2(f, dest / f.name)
    log(f"ferramentas embutidas: {', '.join(sorted(p.name for p in dest.iterdir()))}")


def install_docs(app: Path) -> None:
    shutil.copy2(ROOT.parent / "LICENSE", app / "LICENSE.txt")
    shutil.copy2(ROOT / "packaging" / "THIRD_PARTY_NOTICES.txt", app / "THIRD_PARTY_NOTICES.txt")
    shutil.copy2(ROOT / "packaging" / "icons" / "iris-transcode.png", app / "iris-transcode.png")
    shutil.copy2(PKG / "install-portable.sh", app / "install-portable.sh")
    make_executable(app / "install-portable.sh")


def smoke_test(app: Path) -> None:
    """Run the frozen app with --self-test (imports every module, locates FFmpeg; no window)."""
    exe = app / "IrisTranscode"
    report = BUILD / "self-test.txt"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", IRIS_TRANSCODE_SELFTEST_OUT=str(report))
    r = subprocess.run([str(exe), "--self-test"], env=env, timeout=180)  # noqa: S603
    if report.is_file():
        print(report.read_text(encoding="utf-8"))
    if r.returncode != 0:
        raise SystemExit(f"self-test do executável falhou (código {r.returncode})")
    log(f"self-test ok — executável: {exe}")


# ------------------------------------------------------------------------------------------ package --
def _scaled_icons(dest_root: Path) -> None:
    """hicolor icon theme sizes, scaled from the 1024 px master icon."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage

    _app = QGuiApplication.instance() or QGuiApplication([])
    master = QImage(str(ROOT / "packaging" / "icons" / "iris-transcode.png"))
    if master.isNull():
        raise SystemExit("ícone mestre packaging/icons/iris-transcode.png ilegível")
    for n in HICOLOR_SIZES:
        d = dest_root / f"{n}x{n}" / "apps"
        d.mkdir(parents=True, exist_ok=True)
        master.scaled(n, n, Qt.AspectRatioMode.KeepAspectRatio,
                      Qt.TransformationMode.SmoothTransformation).save(str(d / "iris-transcode.png"))


def _normalize_modes(root: Path) -> None:
    """Debian policy: directories 0755, executables/shared objects 0755, other files 0644."""
    for p in root.rglob("*"):
        if p.is_symlink():
            continue
        if p.is_dir():
            p.chmod(0o755)
        elif p.stat().st_mode & stat.S_IXUSR or p.suffix == ".so" or ".so." in p.name:
            p.chmod(0o755)
        else:
            p.chmod(0o644)


def _changelog_gz(dest: Path) -> None:
    text = (f"iris-transcode ({VERSION}) stable; urgency=medium\n\n"
            f"  * Linux release {VERSION}. See /usr/share/doc/iris-transcode/CHANGELOG.md.\n\n"
            f" -- Iris Transcode contributors <noreply@github.com>  {formatdate(localtime=False)}\n")
    with open(dest, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as z:
        z.write(text.encode("utf-8"))


def build_deb(app: Path) -> Path:
    with tempfile.TemporaryDirectory() as t:
        pkg = Path(t) / "pkg"
        opt = pkg / "opt" / "iris-transcode"
        shutil.copytree(app, opt, symlinks=True)
        (pkg / "usr" / "bin").mkdir(parents=True)
        (pkg / "usr" / "bin" / "iris-transcode").symlink_to("/opt/iris-transcode/IrisTranscode")
        apps = pkg / "usr" / "share" / "applications"
        apps.mkdir(parents=True)
        shutil.copy2(PKG / "iris-transcode.desktop", apps / "iris-transcode.desktop")
        meta = pkg / "usr" / "share" / "metainfo"
        meta.mkdir(parents=True)
        (meta / f"{APP_ID}.metainfo.xml").write_text(
            (PKG / "iris-transcode.metainfo.xml").read_text(encoding="utf-8").replace("@VERSION@", VERSION),
            encoding="utf-8")
        _scaled_icons(pkg / "usr" / "share" / "icons" / "hicolor")
        doc = pkg / "usr" / "share" / "doc" / "iris-transcode"
        doc.mkdir(parents=True)
        shutil.copy2(PKG / "copyright", doc / "copyright")
        shutil.copy2(ROOT / "CHANGELOG.md", doc / "CHANGELOG.md")
        _changelog_gz(doc / "changelog.gz")
        man = pkg / "usr" / "share" / "man" / "man1"
        man.mkdir(parents=True)
        with open(man / "iris-transcode.1.gz", "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0,
                                                                          filename="") as z:
            z.write((PKG / "iris-transcode.1").read_bytes())

        _normalize_modes(pkg)
        size_kb = sum(f.stat().st_size for f in pkg.rglob("*") if f.is_file() and not f.is_symlink()) // 1024
        debian = pkg / "DEBIAN"
        debian.mkdir()
        control = (
            "Package: iris-transcode\n"
            f"Version: {VERSION}\n"
            "Section: video\n"
            "Priority: optional\n"
            f"Architecture: {DEBARCH}\n"
            f"Installed-Size: {size_kb}\n"
            f"Depends: {', '.join(DEPENDS)}\n"
            f"Recommends: {', '.join(RECOMMENDS)}\n"
            f"Suggests: {', '.join(SUGGESTS)}\n"
            "Maintainer: Iris Transcode contributors <noreply@github.com>\n"
            "Homepage: https://github.com/giutr909/Iris-Transcode\n"
            "Description: open-source video downloader and converter\n"
            " Iris Transcode downloads videos and audio from social media and video sites,\n"
            " HLS/DASH streams and direct links (yt-dlp), and converts files to editing and\n"
            " delivery formats (FFmpeg): intermediate codecs for editing, H.264/H.265, AV1,\n"
            " VP9, image sequences and audio-only files.\n"
            " .\n"
            " FFmpeg and a JavaScript runtime are bundled, so nothing else is needed.\n"
        )
        (debian / "control").write_text(control, encoding="utf-8")
        for script in ("postinst", "postrm"):
            shutil.copy2(PKG / "debian" / script, debian / script)
            (debian / script).chmod(0o755)
        md5 = []
        for f in sorted(pkg.rglob("*")):
            if f.is_file() and not f.is_symlink() and debian not in f.parents:
                md5.append(f"{hashlib.md5(f.read_bytes()).hexdigest()}  {f.relative_to(pkg).as_posix()}")  # noqa: S324
        (debian / "md5sums").write_text("\n".join(md5) + "\n", encoding="utf-8")
        (debian / "md5sums").chmod(0o644)
        (debian / "control").chmod(0o644)

        deb = RELEASE / f"iris-transcode_{VERSION}_{DEBARCH}.deb"
        run(["dpkg-deb", "-Zxz", "--build", "--root-owner-group", str(pkg), str(deb)])
    return deb


def package_linux(app: Path, installer: bool) -> list[Path]:
    tgz = RELEASE / f"IrisTranscode-{VERSION}-linux-{ARCH}.tar.gz"
    with tarfile.open(tgz, "w:gz") as t:
        t.add(app, arcname="IrisTranscode")
    out = [tgz]
    if installer:
        if shutil.which("dpkg-deb"):
            out.append(build_deb(app))
        else:
            log("dpkg-deb não encontrado — .deb não gerado (sudo apt install dpkg-dev)")
    sums = RELEASE / f"SHA256SUMS-{VERSION}-linux-{ARCH}.txt"
    sums.write_text("".join(f"{sha256(a)}  {a.name}\n" for a in out), encoding="utf-8")
    return out + [sums]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-installer", action="store_true", help="não gerar o .deb")
    ap.add_argument("--no-tools", action="store_true", help="não embutir FFmpeg/Deno")
    ap.add_argument("--no-deno", action="store_true", help="(legado) Deno já não é embutido por padrão")
    ap.add_argument("--with-deno", action="store_true", help="embutir também o Deno (por padrão usa o Node.js do Playwright)")
    ap.add_argument("--ffmpeg-dir", help="pasta com ffmpeg/ffprobe a embutir em vez de baixar")
    ap.add_argument("--refresh-tools", action="store_true", help="baixar FFmpeg/Deno novamente")
    ap.add_argument("--tools-only", action="store_true", help="só baixar FFmpeg/Deno para ./bin (rodar pelo código-fonte)")
    args = ap.parse_args()

    if not sys.platform.startswith("linux"):
        raise SystemExit("Este build é só para Linux. No Windows/macOS use: python scripts/docker_build.py")
    log(f"Iris Transcode {VERSION} — linux/{ARCH} — Python {platform.python_version()} — glibc {platform.libc_ver()[1]}")
    tools = None if args.no_tools else prepare_tools(args)
    if args.tools_only:  # for running from source: the app looks in <linux>/bin first
        dest = ROOT / "bin"
        dest.mkdir(exist_ok=True)
        for f in wanted_tools(tools, args):
            shutil.copy2(f, dest / f.name)
        log(f"FFmpeg/Deno copiados para {dest}")
        return 0
    app = pyinstaller()
    if tools:
        install_tools(app, wanted_tools(tools, args))
    install_docs(app)
    smoke_test(app)

    RELEASE.mkdir(exist_ok=True)
    artefacts = package_linux(app, not args.no_installer)
    log("pronto:")
    for a in artefacts:
        print(f"    {a}  ({a.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
