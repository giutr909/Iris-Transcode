"""Shared application state for the UI (config, FFmpeg, job queue)."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt5.QtCore import QObject
from PyQt5.QtCore import pyqtSignal as Signal

from ..core import errorlog
from ..core.config import AppConfig, load_config, save_config
from ..core.ffmpeg import Capabilities, find_ffmpeg
from ..core.jobs import Job, JobQueue


class AppContext(QObject):
    """State shared by all pages: configuration, FFmpeg location/capabilities and the job queue."""
    jobChanged = Signal(object)
    capsReady = Signal()
    configChanged = Signal()
    languageChanged = Signal(str)
    themeChanged = Signal(str)  # "light" | "dark" — already saved in the config

    def __init__(self) -> None:
        super().__init__()
        self.config: AppConfig = load_config()
        self.ffmpeg: Path | None = None
        self.caps: Capabilities | None = None
        self.queue = JobQueue(self.config.max_jobs, on_change=self.jobChanged.emit, on_failed=self._log_failure)
        self.refresh_ffmpeg()

    # --- FFmpeg ------------------------------------------------------------ #
    def refresh_ffmpeg(self) -> None:
        """Locate FFmpeg again and detect its capabilities in the background."""
        self.ffmpeg = find_ffmpeg()
        self.caps = None
        if not self.ffmpeg:
            self.capsReady.emit()
            return
        path = self.ffmpeg

        def work() -> None:
            caps = Capabilities.detect(path)
            if self.ffmpeg == path:
                self.caps = caps
            self.capsReady.emit()

        threading.Thread(target=work, daemon=True).start()

    # --- config ------------------------------------------------------------ #
    def set_theme(self, theme: str) -> None:
        """Switch light/dark, save it right away and tell the window (stylesheet + painted parts)."""
        theme = theme if theme in ("light", "dark") else "light"
        self.config.theme = theme
        self.save()
        self.themeChanged.emit(theme)

    def save(self) -> None:
        """Save the configuration and apply it (queue limit...)."""
        save_config(self.config)
        self.queue.set_limit(self.config.max_jobs)
        self.configChanged.emit()

    def _log_failure(self, job: Job) -> None:
        """Called from the worker thread when a job fails: append it to the TXT error log if enabled."""
        if self.config.error_log_enabled:
            errorlog.append(job, self.config.error_log_folder)

    def submit(self, job: Job) -> Job:
        """Queue a job."""
        return self.queue.submit(job)

    @property
    def output_dir(self) -> Path:
        """Default output folder."""
        return Path(self.config.output_dir)
