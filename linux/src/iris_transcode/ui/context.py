"""Shared application state for the UI (config, FFmpeg, job queue)."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .. import __version__
from ..core import errorlog, updater
from ..core.config import AppConfig, load_config, save_config
from ..core.ffmpeg import Capabilities, find_ffmpeg
from ..core.hwaccel import HwProbe, RenderPolicy, detect
from ..core.jobs import Job, JobQueue
from ..i18n import tr


class AppContext(QObject):
    """State shared by all pages: configuration, FFmpeg location/capabilities and the job queue."""
    jobChanged = Signal(object)
    capsReady = Signal()
    gpuReady = Signal()  # GPU encoder detection finished (self.gpu)
    configChanged = Signal()
    languageChanged = Signal(str)
    themeChanged = Signal(str)  # "light" | "dark" — already saved in the config
    updateAvailable = Signal(object)  # updater.UpdateInfo
    updateCheckFinished = Signal(object, str)  # (UpdateInfo | None, status_message)

    def __init__(self) -> None:
        super().__init__()
        self.config: AppConfig = load_config()
        self.ffmpeg: Path | None = None
        self.caps: Capabilities | None = None
        self.gpu: HwProbe | None = None  # working GPU encoders (None while detecting / without FFmpeg)
        self.gpu_detecting = False
        self.latest_update: updater.UpdateInfo | None = None
        self.update_checking = False
        self._startup_update_checked = False
        self.queue = JobQueue(self.config.max_jobs, on_change=self.jobChanged.emit, on_failed=self._log_failure)
        self.refresh_ffmpeg()

    # --- FFmpeg ------------------------------------------------------------ #
    def refresh_ffmpeg(self) -> None:
        """Locate FFmpeg again and detect its capabilities in the background."""
        self.ffmpeg = find_ffmpeg()
        self.caps = None
        self.gpu = None
        if not self.ffmpeg:
            self.capsReady.emit()
            self.gpuReady.emit()
            return
        path = self.ffmpeg

        def work() -> None:
            caps = Capabilities.detect(path)
            if self.ffmpeg != path:
                return
            self.caps = caps
            self.capsReady.emit()
            self._detect_gpu(caps, force=False)

        threading.Thread(target=work, daemon=True).start()

    def redetect_gpu(self) -> None:
        """Run the GPU encoder tests again (Settings → “Detectar novamente”, e.g. after a driver update)."""
        caps = self.caps
        if caps is None or self.gpu_detecting:
            return
        self.gpu = None
        threading.Thread(target=self._detect_gpu, args=(caps, True), daemon=True).start()

    def _detect_gpu(self, caps: Capabilities, force: bool) -> None:
        self.gpu_detecting = True
        self.gpuReady.emit()  # pages show “detecting…”
        try:
            probe = detect(caps, force=force)
        except Exception:  # noqa: BLE001 - detection must never break the app: no GPU means CPU encoding
            probe = HwProbe()
        self.gpu_detecting = False
        if self.caps is caps:
            self.gpu = probe
        self.gpuReady.emit()

    def render_policy(self) -> RenderPolicy:
        """Where to encode video, from Settings → Renderização plus what was detected (CPU until detection ends)."""
        mode = self.config.render_mode if self.config.render_mode in ("auto", "gpu", "cpu") else "auto"
        return RenderPolicy(mode, self.config.render_gpu or "auto", self.gpu)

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

    # --- updates ----------------------------------------------------------- #
    def check_updates(self, manual: bool = False) -> None:
        """Check GitHub Releases in a background thread (signed Ed25519 manifest)."""
        if self.update_checking:
            return
        if not manual and self._startup_update_checked:
            return
        self._startup_update_checked = True
        self.update_checking = True

        def work() -> None:
            try:
                info = updater.check_for_update(__version__)
            except updater.UpdateSecurityError as exc:
                self.update_checking = False
                if manual:
                    self.updateCheckFinished.emit(None, tr("Verificação de segurança falhou: {e}", e=exc))
                else:
                    print(f"[updater] {exc}", file=sys.stderr)
                return
            except updater.UpdateError as exc:
                self.update_checking = False
                if manual:
                    self.updateCheckFinished.emit(None, tr("Não foi possível verificar atualizações: {e}", e=exc))
                return

            self.update_checking = False
            if info is None:
                self.latest_update = None
                self.updateCheckFinished.emit(None, tr("Você já está na versão mais recente ({v}).", v=__version__))
                return
            if not manual and info.version == self.config.skipped_version:
                self.updateCheckFinished.emit(None, "")
                return
            self.latest_update = info
            self.updateAvailable.emit(info)
            self.updateCheckFinished.emit(info, tr("Nova versão disponível: {v}", v=info.version))

        threading.Thread(target=work, daemon=True).start()
