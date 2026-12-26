"""Update notification & verified download dialog."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ..core.updater import UpdateCancelled, UpdateInfo, download_and_verify
from ..i18n import tr
from .common import label
from .context import AppContext


class UpdateDialog(QDialog):
    """Shows release notes, downloads the installer, and verifies SHA-256 before opening."""

    _progress = Signal(int, int)
    _finished = Signal(str)
    _failed = Signal(str)

    def __init__(self, ctx: AppContext, info: UpdateInfo, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.ctx = ctx
        self.info = info
        self._cancel = threading.Event()
        self._downloading = False
        self._downloaded_path: Path | None = None

        self.setWindowTitle(tr("Atualização disponível"))
        self.setMinimumWidth(520)
        self.setModal(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)

        lay.addWidget(label("Nova atualização disponível", "title"))
        lay.addWidget(
            label(
                tr(
                    "Versão {new} (atual: {cur}) · Assinatura Ed25519 verificada",
                    new=info.version,
                    cur=info.current_version,
                ),
                "muted",
                wrap=True,
            )
        )

        notes = QPlainTextEdit()
        notes.setReadOnly(True)
        notes.setPlainText(info.notes.strip() or tr("Sem notas de lançamento."))
        notes.setMinimumHeight(160)
        lay.addWidget(notes, 1)

        if info.asset_name:
            mb = info.expected_size / (1024 * 1024)
            lay.addWidget(
                label(
                    tr("Arquivo: {name} ({mb:.1f} MB)", name=info.asset_name, mb=mb),
                    "muted",
                    wrap=True,
                )
            )

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        lay.addWidget(self.progress)

        self.status = label("", "muted", wrap=True)
        self.status.setVisible(False)
        lay.addWidget(self.status)

        row = QHBoxLayout()
        row.setSpacing(8)

        self.skip_btn = QPushButton(tr("Ignorar esta versão"))
        self.skip_btn.clicked.connect(self._skip)
        row.addWidget(self.skip_btn)

        self.github_btn = QPushButton(tr("Abrir no GitHub"))
        self.github_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.info.release_url)))
        row.addWidget(self.github_btn)

        row.addStretch(1)

        self.folder_btn = QPushButton(tr("Abrir pasta"))
        self.folder_btn.setVisible(False)
        self.folder_btn.clicked.connect(self._open_folder)
        row.addWidget(self.folder_btn)

        self.open_btn = QPushButton(tr("Abrir instalador"))
        self.open_btn.setObjectName("primary")
        self.open_btn.setVisible(False)
        self.open_btn.clicked.connect(self._open_installer)
        row.addWidget(self.open_btn)

        self.download_btn = QPushButton(tr("Baixar atualização"))
        self.download_btn.setObjectName("primary")
        self.download_btn.setVisible(bool(info.asset_url))
        self.download_btn.clicked.connect(self._start_download)
        row.addWidget(self.download_btn)

        self.close_btn = QPushButton(tr("Depois"))
        self.close_btn.clicked.connect(self._on_close_click)
        row.addWidget(self.close_btn)

        lay.addLayout(row)

        self._progress.connect(self._on_progress)
        self._finished.connect(self._on_finished)
        self._failed.connect(self._on_failed)

    def _start_download(self) -> None:
        if self._downloading:
            return
        self._downloading = True
        self._cancel.clear()
        self.download_btn.setEnabled(False)
        self.skip_btn.setEnabled(False)
        self.close_btn.setText(tr("Cancelar"))
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.status.setText(tr("Baixando e verificando SHA-256…"))
        self.status.setVisible(True)

        def work() -> None:
            try:
                path = download_and_verify(
                    self.info,
                    on_progress=lambda got, total: self._progress.emit(got, total),
                    cancel=self._cancel,
                )
                self._finished.emit(str(path))
            except UpdateCancelled:
                self._failed.emit("")
            except Exception as exc:  # noqa: BLE001
                self._failed.emit(str(exc))

        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, got: int, total: int) -> None:
        pct = int(got * 100 / total) if total > 0 else 0
        self.progress.setValue(min(100, max(0, pct)))

    def _on_finished(self, path_str: str) -> None:
        self._downloading = False
        self._downloaded_path = Path(path_str)
        self.progress.setValue(100)
        self.status.setText(tr("✓ Integridade SHA-256 verificada"))
        self.download_btn.setVisible(False)
        self.open_btn.setVisible(True)
        self.folder_btn.setVisible(True)
        self.close_btn.setText(tr("Fechar"))
        self.skip_btn.setEnabled(True)

    def _on_failed(self, err: str) -> None:
        self._downloading = False
        self.download_btn.setEnabled(True)
        self.skip_btn.setEnabled(True)
        self.close_btn.setText(tr("Depois"))
        if err:
            self.status.setText(tr("Erro na verificação: {e}", e=err))
            self.status.setVisible(True)
        else:
            self.progress.setVisible(False)
            self.status.setText(tr("Download cancelado."))
            self.status.setVisible(True)

    def _open_installer(self) -> None:
        if self._downloaded_path is None or not self._downloaded_path.is_file():
            return
        if self._downloaded_path.suffix.lower() == ".exe":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._downloaded_path)))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._downloaded_path.parent)))

    def _open_folder(self) -> None:
        if self._downloaded_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._downloaded_path.parent)))

    def _skip(self) -> None:
        self.ctx.config.skipped_version = self.info.version
        self.ctx.save()
        self.reject()

    def _on_close_click(self) -> None:
        if self._downloading:
            self._cancel.set()
            return
        self.reject()

    def closeEvent(self, e) -> None:  # noqa: N802, ANN001
        if self._downloading:
            self._cancel.set()
        super().closeEvent(e)
