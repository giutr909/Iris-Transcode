"""Per-user config/data locations (Linux: XDG Base Directory / xdg-user-dirs)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

APP_NAME = "Iris Transcode"


def _base() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    return Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".config"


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


def _restore_lib_path(env: dict[str, str]) -> None:
    """Undo the bootloader's ``LD_LIBRARY_PATH`` (it keeps the user's own value in ``LD_LIBRARY_PATH_ORIG``)."""
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig:
        env["LD_LIBRARY_PATH"] = orig
    else:
        env.pop("LD_LIBRARY_PATH", None)


def child_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for external programs (file manager, browsers, a system FFmpeg...).

    In the frozen app the bundled Qt/OpenSSL libraries would otherwise leak into every child process through
    ``LD_LIBRARY_PATH`` (and the Qt plugin variables), making system programs crash or misbehave.
    """
    env = dict(os.environ if base is None else base)
    if not is_frozen():
        return env
    _restore_lib_path(env)
    bundle = str(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)))
    for var in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        if env.get(var, "").startswith(bundle):
            env.pop(var)
    return env


def restore_system_env() -> None:
    """Give this process the user's ``LD_LIBRARY_PATH`` back, so every library that spawns programs (yt-dlp,
    Playwright, Qt's URL opener) starts them with the system's libraries. The dynamic loader of the running
    process read the variable at start-up, so the app keeps finding its own bundled libraries."""
    if is_frozen():
        env = dict(os.environ)
        _restore_lib_path(env)
        os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if "LD_LIBRARY_PATH" in env:
            os.environ["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH"]
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)


def bundled_bin_dirs() -> list[Path]:
    """Folders that may hold tools shipped with the app (ffmpeg, ffprobe, deno), in priority order."""
    dirs: list[Path] = []
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs.append(Path(meipass) / "bin")
        dirs.append(Path(sys.executable).resolve().parent / "bin")  # /opt/iris-transcode/bin (.deb)
    else:  # running from source: `python scripts/build.py --tools-only` fills <repo>/linux/bin
        dirs.append(Path(__file__).resolve().parents[3] / "bin")
    return dirs


def system_bin_dirs() -> list[Path]:
    """Common folders that a GUI app launched from the desktop menu may not get on PATH."""
    return [Path("/usr/local/bin"), Path("/usr/bin"), Path("/snap/bin"), Path.home() / ".local" / "bin",
            Path.home() / ".deno" / "bin"]


def find_bundled(tool: str, include_system: bool = False) -> Path | None:
    """Return a tool shipped with the app (optionally also from the system folders)."""
    dirs = bundled_bin_dirs() + (system_bin_dirs() if include_system else [])
    for d in dirs:
        p = d / tool
        if p.is_file() and os.access(p, os.X_OK):
            return p
    return None


def _xdg_user_dir(name: str) -> Path | None:
    """Read ``XDG_<NAME>_DIR`` from the environment or ``~/.config/user-dirs.dirs`` (localised folder names)."""
    key = f"XDG_{name}_DIR"
    value = os.environ.get(key, "")
    if not value:
        try:
            text = (_base() / "user-dirs.dirs").read_text(encoding="utf-8")
        except OSError:
            return None
        m = re.search(rf'^\s*{key}\s*=\s*"?([^"\n]*)"?\s*$', text, re.MULTILINE)
        if not m:
            return None
        value = m.group(1)
    value = value.replace("$HOME", str(Path.home()))
    p = Path(os.path.expanduser(value))
    # xdg-user-dirs sets a disabled folder to $HOME itself: treat that as "not configured"
    return p if p.is_absolute() and p.is_dir() and p != Path.home() else None


def downloads_dir() -> Path:
    """The user's Downloads folder (honours a localised/relocated folder, e.g. ~/Transferências)."""
    xdg = _xdg_user_dir("DOWNLOAD")
    if xdg:
        return xdg
    d = Path.home() / "Downloads"
    return d if d.is_dir() else Path.home()


def legacy_output_dir() -> Path:
    """Default output folder of the old OpenDL releases (kept to migrate old configs)."""
    videos = _xdg_user_dir("VIDEOS") or Path.home() / "Videos"
    return (videos if videos.is_dir() else Path.home()) / "OpenDL"


def default_output_dir() -> Path:
    """Default output folder: the user's Downloads folder."""
    return downloads_dir()
