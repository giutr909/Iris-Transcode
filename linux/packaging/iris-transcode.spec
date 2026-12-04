# PyInstaller spec — builds Iris Transcode for Linux (onedir: dist/IrisTranscode/IrisTranscode).
# Prefer running `python scripts/build.py`, which also bundles FFmpeg/Deno and creates the .tar.gz and .deb.
# Direct use:  pyinstaller --noconfirm packaging/iris-transcode.spec

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - injected by PyInstaller
SRC = ROOT / "src"

datas = [(str(SRC / "iris_transcode" / "assets"), "iris_transcode/assets")]
binaries = []
hiddenimports = collect_submodules("iris_transcode") + ["PySide6.QtDBus"]

# yt-dlp loads extractors/plugins dynamically; secretstorage/jeepney decrypt Chromium cookies via the keyring.
for pkg in ("yt_dlp", "yt_dlp_ejs", "secretstorage", "jeepney"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:  # noqa: BLE001 - optional package not installed
        continue
    datas += d
    binaries += b
    hiddenimports += h

# Browser "sniffer": drives the system Chrome/Chromium/Edge through Playwright's bundled Node driver.
try:
    import playwright  # noqa: F401

    hiddenimports += ["playwright.sync_api"]
except ImportError:
    pass

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "ruff", "IPython", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="IrisTranscode",
    console=False,
    strip=False,
    upx=False,
    target_arch=None,
)

coll = COLLECT(exe, a.binaries, a.datas, name="IrisTranscode", strip=False, upx=False)  # noqa: F821
