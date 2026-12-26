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

for pkg in ("yt_dlp", "yt_dlp_ejs", "certifi", "Cryptodome"):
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
    excludes=["tkinter", "pytest", "ruff", "IPython", "matplotlib", "numpy", "PySide6.QtNetwork"],
    noarchive=False,
)


# --- size trimming: drop files the app never loads (it uses only QtCore/QtGui/QtWidgets) -------------
def _unused(dest: str) -> bool:
    d = dest.replace("\\", "/").lower()
    name = d.rsplit("/", 1)[-1]
    return (
        name == "opengl32sw.dll"  # software OpenGL fallback (~20 MB): no OpenGL/QML in a Widgets app
        or d.startswith("pyside6/translations/")  # Qt's own .qm files: the app has its own i18n, no QTranslator
        or name in ("qt6network.dll", "libqt6network.so.6")  # QtNetwork is not used (excluded above)
        or d.startswith(("pyside6/plugins/tls/", "pyside6/plugins/networkinformation/",
                         "pyside6/qt/plugins/tls/", "pyside6/qt/plugins/networkinformation/"))
        or d.startswith(("pyside6/plugins/generic/", "pyside6/qt/plugins/generic/"))  # TUIO touch (needs QtNetwork)
        or name == "qdirect2d.dll"  # experimental platform plugin; Qt uses qwindows
        or name in ("libssl-3-x64.dll", "libcrypto-3-x64.dll")  # Qt's OpenSSL (TLS plugin); Python has its own
        or d.startswith("playwright/driver/package/types/")  # TypeScript declarations, never loaded
    )


a.binaries = [e for e in a.binaries if not _unused(e[0])]
a.datas = [e for e in a.datas if not _unused(e[0])]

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
