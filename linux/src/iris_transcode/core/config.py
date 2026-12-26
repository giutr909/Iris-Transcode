"""Persistent application configuration (JSON in the user config directory)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .paths import data_dir, default_output_dir, legacy_output_dir
from .settings import ConvertSettings

CONFIG_VERSION = 2


@dataclass
class AppConfig:
    """Everything the app remembers between runs (saved as JSON in the user's config folder)."""
    output_dir: str = ""
    theme: str = "light"  # light | dark  (first run = light; "Restaurar padrão" in Settings goes back to it)
    language: str = ""  # pt | en | es  ("" = follow the system language)
    max_jobs: int = 4  # simultaneous tasks; 0 = no limit
    close_action: str = "ask"  # ask | tray | quit
    cookies_browser: str = ""  # firefox, chrome, chromium, ...
    cookies_file: str = ""
    proxy: str = ""
    rate_limit: str = ""  # e.g. "2M"
    concurrent_fragments: int = 4
    playlist_folder: bool = True  # playlists are saved in a new folder named after the playlist
    sniffer_browser: str = "auto"  # auto | chrome | chromium | msedge
    last_convert: dict = field(default_factory=dict)
    download_prefs: dict = field(default_factory=dict)  # last audio/video choices on the Download page
    user_presets: list = field(default_factory=list)  # saved conversion presets: {"name", "description", "settings"}
    error_log_enabled: bool = False  # append failures to IrisTranscode-erros.txt
    error_log_dir: str = ""  # folder of the error log ("" = default output folder)
    render_mode: str = "auto"  # auto | gpu | cpu — where video is encoded (Settings → Renderização)
    render_gpu: str = "auto"  # preferred GPU encoder family (hwaccel.FAMILIES key) or "auto"
    check_updates: bool = True  # check GitHub Releases on startup
    skipped_version: str = ""  # version ignored by the user in the update dialog
    version: int = CONFIG_VERSION

    def __post_init__(self) -> None:
        if not self.output_dir:
            self.output_dir = str(default_output_dir())

    def convert_settings(self) -> ConvertSettings:
        """Last conversion settings used on the Converter page (trim/extra args always cleared)."""
        s = ConvertSettings.from_dict(self.last_convert) if self.last_convert else ConvertSettings()
        return s.copy(trim_start="", trim_end="", extra_args="")  # trimming / extra args are not offered in the UI

    @property
    def error_log_folder(self) -> Path:
        """Folder where ``IrisTranscode-erros.txt`` is written."""
        return Path(self.error_log_dir or default_output_dir())


def _config_file():
    return data_dir() / "config.json"


def _migrate(raw: dict) -> dict:
    """Bring configs saved by older versions to the current defaults."""
    if int(raw.get("version", 1) or 1) < 2:
        # old defaults: <Videos>/OpenDL and 2 simultaneous tasks
        try:
            if not raw.get("output_dir") or Path(raw["output_dir"]) == legacy_output_dir():
                raw["output_dir"] = str(default_output_dir())
        except (TypeError, ValueError):
            raw["output_dir"] = str(default_output_dir())
        if raw.get("max_jobs") in (None, 2):
            raw["max_jobs"] = 4
        raw["version"] = CONFIG_VERSION
    return raw


def load_config() -> AppConfig:
    """Read the saved configuration (migrating older versions); defaults if missing or unreadable."""
    try:
        raw = _migrate(json.loads(_config_file().read_text(encoding="utf-8")))
        known = {f.name for f in fields(AppConfig)}
        return AppConfig(**{k: v for k, v in raw.items() if k in known})
    except (OSError, ValueError, TypeError):
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    """Write the configuration to disk."""
    path = _config_file()
    path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
