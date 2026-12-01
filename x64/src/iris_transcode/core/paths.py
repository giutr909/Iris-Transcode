"""Per-user config/data locations."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Iris Transcode"


def _base() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


LEGACY_APP_NAME = "OpenDL"  # the project's former name


def data_dir() -> Path:
    d = _base() / APP_NAME
    if not d.exists():
        _migrate_legacy(d)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _migrate_legacy(new: Path) -> None:
    """Bring the settings of a previous OpenDL install to the new folder (first run only)."""
    old = _base() / LEGACY_APP_NAME
    cfg = old / "config.json"
    if not cfg.is_file():
        return
    try:
        new.mkdir(parents=True, exist_ok=True)
        (new / "config.json").write_bytes(cfg.read_bytes())
    except OSError:
        pass


def is_frozen() -> bool:
    """True when running from a PyInstaller bundle (the standalone executable)."""
    return bool(getattr(sys, "frozen", False))


def bundled_bin_dirs() -> list[Path]:
    """Folders that may hold tools shipped with the app (ffmpeg, ffprobe, deno), in priority order."""
    dirs: list[Path] = []
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs.append(Path(meipass) / "bin")
        dirs.append(Path(sys.executable).parent / "bin")
    else:  # running from source: `python scripts/build.py --tools-only` fills <repo>/bin
        dirs.append(Path(__file__).resolve().parents[3] / "bin")
    return dirs


def system_bin_dirs() -> list[Path]:
    """Common package-manager folders that GUI apps don't get on PATH (e.g. launched from Finder)."""
    if sys.platform == "darwin":
        return [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/opt/local/bin")]
    if os.name != "nt":
        return [Path("/usr/local/bin"), Path("/usr/bin"), Path("/snap/bin"), Path.home() / ".deno" / "bin"]
    return []


def find_bundled(tool: str, include_system: bool = False) -> Path | None:
    """Return a tool shipped with the app or installed into the data dir (optionally also system dirs)."""
    name = f"{tool}.exe" if os.name == "nt" else tool
    dirs = bundled_bin_dirs() + (system_bin_dirs() if include_system else [])
    for d in dirs:
        p = d / name
        if p.is_file():
            return p
    return None


def downloads_dir() -> Path:
    """The user's Downloads folder (honours a relocated Downloads folder on Windows)."""
    if os.name == "nt":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]

            u = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B")  # FOLDERID_Downloads
            guid = _GUID.from_buffer_copy(u.bytes_le)
            buf = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(buf)) == 0:
                path = Path(buf.value)
                ctypes.windll.ole32.CoTaskMemFree(buf)
                if path.is_dir():
                    return path
        except Exception:  # noqa: BLE001
            pass
    elif sys.platform != "darwin":
        xdg = os.environ.get("XDG_DOWNLOAD_DIR")
        if xdg and Path(xdg).is_dir():
            return Path(xdg)
    d = Path.home() / "Downloads"
    return d if d.is_dir() else Path.home()


def legacy_output_dir() -> Path:
    """Default output folder of the old OpenDL releases (kept to migrate old configs)."""
    videos = Path.home() / "Videos"
    return (videos if videos.is_dir() else Path.home()) / "OpenDL"


def default_output_dir() -> Path:
    """Default output folder: the user's Downloads folder."""
    return downloads_dir()
