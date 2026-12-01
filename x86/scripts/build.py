"""Build the standalone Iris Transcode app and its installers for the current OS.

    python scripts/build.py                 # app + bundled FFmpeg/Deno + installers
    python scripts/build.py --no-installer  # just the portable folder/archive
    python scripts/build.py --ffmpeg-dir /path/with/ffmpeg   # bundle your own FFmpeg (required to bundle on macOS)

Outputs (in ./release):
    Windows : IrisTranscode-<ver>-windows-legacy-<arch>.zip (portable) and IrisTranscode-<ver>-windows-legacy-<arch>-setup.exe
              (Inno Setup, if installed); <arch> is x86 with a 32-bit Python, x64 with a 64-bit one
    macOS   : IrisTranscode-<ver>-macos-<arch>.dmg
    Linux   : IrisTranscode-<ver>-linux-<arch>.tar.gz and iris-transcode_<ver>_<debarch>.deb (if dpkg-deb is available)
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "src" / "iris_transcode" / "__init__.py").read_text()).group(1)

BTBN = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"
DENO = "https://github.com/denoland/deno/releases/latest/download"
# BtbN publishes no 32-bit Windows build; this fork runs the same scripts for win32 (with checksums).
FFMPEG_WIN32 = "https://github.com/defisym/FFmpeg-Builds-Win32/releases/download/latest"
FFMPEG_WIN32_ARCHIVE = "ffmpeg-n9.0-latest-win32-gpl-shared-9.0.zip"

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
MACHINE = platform.machine().lower()
ARCH = "arm64" if MACHINE in ("arm64", "aarch64") else "x64"
if IS_WIN and struct.calcsize("P") == 4:  # 32-bit Python -> 32-bit (x86) build
    ARCH = "x86"
EDITION = "legacy"  # this folder builds the legacy edition (older Windows, 32/64-bit)
EXE = ".exe" if IS_WIN else ""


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
    if IS_MAC:
        log("macOS: nenhum build estático oficial com URL estável — FFmpeg não será embutido.")
        log("       O app usa o FFmpeg do Homebrew (brew install ffmpeg) ou passe --ffmpeg-dir.")
        return
    base = BTBN
    if IS_WIN and ARCH == "x86":
        base, archive = FFMPEG_WIN32, FFMPEG_WIN32_ARCHIVE
    elif IS_WIN:
        archive = "ffmpeg-master-latest-win64-gpl-shared.zip"
    else:
        archive = f"ffmpeg-master-latest-{'linuxarm64' if ARCH == 'arm64' else 'linux64'}-gpl.tar.xz"
    sums = fetch_text(f"{base}/checksums.sha256")
    expected = next((ln.split()[0] for ln in sums.splitlines() if ln.strip().endswith(archive)), None)
    path = download(f"{base}/{archive}", tmp / archive)
    verify(path, expected)
    extract = tmp / "ffmpeg"
    if archive.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            z.extractall(extract)
    else:
        with tarfile.open(path) as t:
            if hasattr(tarfile, "data_filter"):
                t.extractall(extract, filter="data")
            else:  # pragma: no cover - Python < 3.10.12
                t.extractall(extract)  # noqa: S202
    top = next(extract.iterdir())
    for f in (top / "bin").iterdir():
        if f.name.startswith("ffplay"):
            continue
        if f.name.startswith(("ffmpeg", "ffprobe")) or f.suffix.lower() == ".dll":
            shutil.copy2(f, out / f.name)
            if not IS_WIN:
                make_executable(out / f.name)
    lic = top / "LICENSE.txt"
    if lic.is_file():
        shutil.copy2(lic, out / "FFMPEG-LICENSE.txt")


def fetch_deno(out: Path, tmp: Path) -> None:
    target = {
        ("win32", "x64"): "x86_64-pc-windows-msvc",
        ("darwin", "x64"): "x86_64-apple-darwin",
        ("darwin", "arm64"): "aarch64-apple-darwin",
        ("linux", "x64"): "x86_64-unknown-linux-gnu",
        ("linux", "arm64"): "aarch64-unknown-linux-gnu",
    }.get((sys.platform if sys.platform in ("win32", "darwin") else "linux", ARCH))
    if not target:
        log(f"Deno: plataforma sem build oficial ({sys.platform}/{ARCH}) — pulando")
        return
    name = f"deno-{target}.zip"
    m = re.search(r"\b([0-9a-fA-F]{64})\b", fetch_text(f"{DENO}/{name}.sha256sum"))
    path = download(f"{DENO}/{name}", tmp / name)
    verify(path, m.group(1) if m else None)
    with zipfile.ZipFile(path) as z:
        z.extract(f"deno{EXE}", out)
    if not IS_WIN:
        make_executable(out / f"deno{EXE}")


def prepare_tools(args: argparse.Namespace) -> Path:
    """Fill build/tools/<plat> with ffmpeg/ffprobe/deno (cached between builds)."""
    tools = BUILD / "tools" / f"{sys.platform}-{ARCH}"
    if args.refresh_tools and tools.exists():
        shutil.rmtree(tools)
    tools.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iris-transcode-build-") as t:
        tmp = Path(t)
        if args.ffmpeg_dir:
            src = Path(args.ffmpeg_dir)
            for f in src.iterdir():
                if f.name.startswith(("ffmpeg", "ffprobe")) or f.suffix.lower() in (".dll", ".dylib"):
                    shutil.copy2(f, tools / f.name)
            log(f"FFmpeg copiado de {src}")
        elif not (tools / f"ffmpeg{EXE}").is_file():
            fetch_ffmpeg(tools, tmp)
        if not args.no_deno and not (tools / f"deno{EXE}").is_file():
            fetch_deno(tools, tmp)
    return tools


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
    return DIST / ("IrisTranscode.app" if IS_MAC else "IrisTranscode")


def exe_dir(app: Path) -> Path:
    return app / "Contents" / "MacOS" if IS_MAC else app


def install_tools(app: Path, tools: Path) -> None:
    dest = exe_dir(app) / "bin"
    dest.mkdir(parents=True, exist_ok=True)
    for f in tools.iterdir():
        shutil.copy2(f, dest / f.name)
    docs = app / "Contents" / "Resources" if IS_MAC else app
    shutil.copy2(ROOT.parent / "LICENSE", docs / "LICENSE.txt")
    shutil.copy2(ROOT / "packaging" / "THIRD_PARTY_NOTICES.txt", docs / "THIRD_PARTY_NOTICES.txt")
    log(f"ferramentas embutidas: {', '.join(sorted(p.name for p in dest.iterdir() if not p.suffix == '.dll'))}")
    if IS_MAC:  # tools were added after PyInstaller signed the bundle: re-sign ad-hoc
        run(["codesign", "--force", "--deep", "--sign", "-", str(app)])


def smoke_test(app: Path) -> None:
    """Run the frozen app with --self-test (imports every module, locates FFmpeg; no window)."""
    exe = exe_dir(app) / f"IrisTranscode{EXE}"
    report = BUILD / "self-test.txt"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", IRIS_TRANSCODE_SELFTEST_OUT=str(report))
    r = subprocess.run([str(exe), "--self-test"], env=env, timeout=180)  # noqa: S603
    if report.is_file():
        print(report.read_text(encoding="utf-8"))
    if r.returncode != 0:
        raise SystemExit(f"self-test do executável falhou (código {r.returncode})")
    log(f"self-test ok — executável: {exe}")


# ------------------------------------------------------------------------------------------ package --
def package_windows(app: Path, installer: bool) -> list[Path]:
    out = [Path(shutil.make_archive(str(RELEASE / f"IrisTranscode-{VERSION}-windows-{EDITION}-{ARCH}"), "zip", DIST, app.name))]
    if installer:
        iscc = shutil.which("ISCC") or next((str(p) for p in (
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
        ) if p.is_file()), None)
        if iscc:
            run([iscc, "/Q", f"/DAppVersion={VERSION}", f"/DSourceDir={app}", f"/DOutputDir={RELEASE}",
                 f"/DArch={ARCH}", f"/DIconFile={ROOT / 'packaging' / 'icons' / 'iris-transcode.ico'}",
                 str(ROOT / "packaging" / "windows" / "iris-transcode.iss")])
            out.append(RELEASE / f"IrisTranscode-{VERSION}-windows-{EDITION}-{ARCH}-setup.exe")
        else:
            log("Inno Setup (ISCC) não encontrado — instalador .exe não gerado (winget install JRSoftware.InnoSetup)")
    return out


def package_macos(app: Path, installer: bool) -> list[Path]:
    dmg = RELEASE / f"IrisTranscode-{VERSION}-macos-{ARCH}.dmg"
    with tempfile.TemporaryDirectory() as t:
        stage = Path(t) / "Iris Transcode"
        stage.mkdir()
        run(["ditto", str(app), str(stage / app.name)])
        (stage / "Applications").symlink_to("/Applications")
        run(["hdiutil", "create", "-volname", "Iris Transcode", "-srcfolder", str(stage), "-ov", "-format", "UDZO", str(dmg)])
    return [dmg]


DESKTOP = """[Desktop Entry]
Type=Application
Name=Iris Transcode
GenericName=Video Downloader & Converter
Comment=Download and convert videos (yt-dlp + FFmpeg)
Exec=/opt/iris-transcode/IrisTranscode %U
Icon=iris-transcode
Terminal=false
Categories=AudioVideo;Video;Network;
"""


def package_linux(app: Path, installer: bool) -> list[Path]:
    tgz = RELEASE / f"IrisTranscode-{VERSION}-linux-{ARCH}.tar.gz"
    shutil.copy2(ROOT / "packaging" / "icons" / "iris-transcode.png", app / "iris-transcode.png")
    with tarfile.open(tgz, "w:gz") as t:
        t.add(app, arcname="IrisTranscode")
    out = [tgz]
    if installer and shutil.which("dpkg-deb"):
        debarch = "arm64" if ARCH == "arm64" else "amd64"
        with tempfile.TemporaryDirectory() as t:
            pkg = Path(t) / "pkg"
            shutil.copytree(app, pkg / "opt" / "iris-transcode", symlinks=True)
            (pkg / "usr" / "bin").mkdir(parents=True)
            (pkg / "usr" / "bin" / "iris-transcode").symlink_to("/opt/iris-transcode/IrisTranscode")
            apps = pkg / "usr" / "share" / "applications"
            apps.mkdir(parents=True)
            (apps / "iris-transcode.desktop").write_text(DESKTOP)
            icons = pkg / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps"
            icons.mkdir(parents=True)
            shutil.copy2(ROOT / "packaging" / "icons" / "iris-transcode.png", icons / "iris-transcode.png")
            size_kb = sum(f.stat().st_size for f in pkg.rglob("*") if f.is_file() and not f.is_symlink()) // 1024
            (pkg / "DEBIAN").mkdir()
            (pkg / "DEBIAN" / "control").write_text(
                f"Package: iris-transcode\nVersion: {VERSION}\nSection: video\nPriority: optional\nArchitecture: {debarch}\n"
                f"Installed-Size: {size_kb}\n"
                "Depends: libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libfontconfig1, libdbus-1-3, "
                "libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0\n"
                "Maintainer: Iris Transcode contributors <noreply@github.com>\n"
                "Homepage: https://github.com/giutr909/Iris-Transcode\n"
                "Description: Open-source video downloader and converter\n"
                " Downloads from YouTube, X, Instagram, TikTok, Facebook, HLS/DASH and more (yt-dlp)\n"
                " and converts to professional formats (FFmpeg): ProRes, DNxHR, H.264/H.265, AV1...\n"
            )
            deb = RELEASE / f"iris-transcode_{VERSION}_{debarch}.deb"
            run(["dpkg-deb", "--build", "--root-owner-group", str(pkg), str(deb)])
            out.append(deb)
    elif installer:
        log("dpkg-deb não encontrado — .deb não gerado")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-installer", action="store_true", help="não gerar instalador (.exe setup/.dmg/.deb)")
    ap.add_argument("--no-tools", action="store_true", help="não embutir FFmpeg/Deno")
    ap.add_argument("--no-deno", action="store_true", help="não embutir Deno (runtime JS do YouTube)")
    ap.add_argument("--ffmpeg-dir", help="pasta com ffmpeg/ffprobe a embutir em vez de baixar")
    ap.add_argument("--refresh-tools", action="store_true", help="baixar FFmpeg/Deno novamente")
    ap.add_argument("--tools-only", action="store_true", help="só baixar FFmpeg/Deno para ./bin (rodar pelo código-fonte)")
    args = ap.parse_args()

    log(f"Iris Transcode {VERSION} — {sys.platform}/{ARCH} — Python {platform.python_version()}")
    tools = None if args.no_tools else prepare_tools(args)
    if args.tools_only:  # for running from source: the app looks in <repo>/bin first
        dest = ROOT / "bin"
        dest.mkdir(exist_ok=True)
        for f in tools.iterdir():
            shutil.copy2(f, dest / f.name)
        log(f"FFmpeg/Deno copiados para {dest}")
        return 0
    app = pyinstaller()
    if tools:
        install_tools(app, tools)
    smoke_test(app)

    RELEASE.mkdir(exist_ok=True)
    pack = package_windows if IS_WIN else package_macos if IS_MAC else package_linux
    artefacts = pack(app, not args.no_installer)
    log("pronto:")
    for a in artefacts:
        print(f"    {a}  ({a.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
