# PyInstaller spec — builds Iris Transcode for Windows, macOS and Linux.
# Prefer running `python scripts/build.py`, which also bundles FFmpeg/Deno and creates the installers.
# Direct use:  pyinstaller --noconfirm packaging/iris-transcode.spec

import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - injected by PyInstaller
SRC = ROOT / "src"
ICONS = ROOT / "packaging" / "icons"
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', (SRC / "iris_transcode" / "__init__.py").read_text()).group(1)

datas = [(str(SRC / "iris_transcode" / "assets"), "iris_transcode/assets")]
binaries = []
hiddenimports = collect_submodules("iris_transcode")

for pkg in ("yt_dlp", "yt_dlp_ejs"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# Browser "sniffer" (optional): uses the system Edge/Chrome through Playwright's bundled driver.
try:
    import playwright  # noqa: F401

    hiddenimports += ["playwright.sync_api"]
except ImportError:
    pass

if sys.platform == "win32":
    icon = str(ICONS / "iris-transcode.ico")
elif sys.platform == "darwin":
    icon = str(ICONS / "iris-transcode.icns") if (ICONS / "iris-transcode.icns").is_file() else str(ICONS / "iris-transcode.png")
else:
    icon = None

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "ruff", "IPython", "matplotlib", "numpy", "PySide6", "PySide2"],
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
    icon=icon,
    upx=False,
    target_arch=None,
)

coll = COLLECT(exe, a.binaries, a.datas, name="IrisTranscode", upx=False)  # noqa: F821

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name="IrisTranscode.app",
        icon=icon,
        bundle_identifier="io.github.iristranscode",
        version=VERSION,
        info_plist={
            "CFBundleName": "Iris Transcode",
            "CFBundleDisplayName": "Iris Transcode",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
