"""Dialog that drives the browser sniffer and lists the media streams it finds."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt5.QtCore import QThread
from PyQt5.QtCore import pyqtSignal as Signal
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..core.downloader import human_bytes
from ..core.sniffer import SniffedMedia, sniff
from ..i18n import tr
from .common import label


class SniffThread(QThread):
    found = Signal(object)
    status = Signal(str)
    drm = Signal(str)  # DRM system the page's player uses (Widevine, PlayReady...)
    done = Signal(object, str)  # cookie path | None, error

    def __init__(self, url: str, browser: str) -> None:
        super().__init__()
        self.url, self.browser = url, browser
        self.stop = threading.Event()

    def run(self) -> None:
        try:
            cookies = sniff(self.url, self.stop, self.found.emit, self.browser, on_status=self.status.emit,
                            on_drm=self.drm.emit)
            self.done.emit(cookies, "")
        except Exception as exc:  # noqa: BLE001
            self.done.emit(None, str(exc))


class SnifferDialog(QDialog):
    """Opens a real browser; the user plays the video; detected streams appear in the table."""

    downloadRequested = Signal(object, object)  # SniffedMedia, cookie file path | None

    def __init__(self, parent, url: str, browser: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Buscar vídeo no navegador"))
        self.resize(820, 460)
        self.media: list[SniffedMedia] = []
        self._pending: SniffedMedia | None = None
        self._cookies: Path | None = None
        self.drm = ""  # set when the page's player plays DRM-protected (encrypted) media

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(label("Um navegador foi aberto. Reproduza o vídeo na página — os fluxos detectados aparecem abaixo.", wrap=True))
        self.status = label("Iniciando…", "muted")
        lay.addWidget(self.status)
        self.drm_lb = label("", "warn", wrap=True)
        self.drm_lb.hide()
        lay.addWidget(self.drm_lb)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Tipo"), tr("Tamanho"), "URL"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 90)
        self.table.itemDoubleClicked.connect(lambda _i: self._download())
        lay.addWidget(self.table, 1)
        tip = QLabel(tr("Dica: manifestos HLS (.m3u8) e DASH (.mpd) costumam ser a melhor opção. Conteúdo com DRM não pode ser baixado."))
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        row = QHBoxLayout()
        self.copy_btn = QPushButton(tr("Copiar URL"))
        self.copy_btn.clicked.connect(self._copy)
        self.dl_btn = QPushButton(tr("Baixar selecionado"))
        self.dl_btn.setObjectName("primary")
        self.dl_btn.clicked.connect(self._download)
        self.stop_btn = QPushButton(tr("Parar e fechar navegador"))
        self.stop_btn.clicked.connect(self._stop)
        row.addWidget(self.copy_btn)
        row.addStretch(1)
        row.addWidget(self.stop_btn)
        row.addWidget(self.dl_btn)
        lay.addLayout(row)

        self.worker = SniffThread(url, browser)
        self.worker.found.connect(self._on_found)
        self.worker.status.connect(self.status.setText)
        self.worker.drm.connect(self._on_drm)
        self.worker.done.connect(self._on_done)
        self.worker.start()

    def _kind_text(self, m: SniffedMedia) -> str:
        return tr(m.label) + (f" · {self.drm}" if self.drm else "")

    def _on_drm(self, name: str) -> None:
        """The player switched to encrypted playback: say so at once and tag the streams."""
        self.drm = name
        self.drm_lb.setText(tr("⚠ Este player reproduz o vídeo com proteção DRM ({d}). Fluxos criptografados não "
                               "podem ser baixados nem convertidos.", d=name))
        self.drm_lb.show()
        for r, m in enumerate(self.media):
            it = self.table.item(r, 0)
            if it is not None:
                it.setText(self._kind_text(m))

    def _on_found(self, m: SniffedMedia) -> None:
        self.media.append(m)
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, text in enumerate((self._kind_text(m), human_bytes(m.size) or "—", m.url)):
            it = QTableWidgetItem(text)
            it.setToolTip(m.url)
            self.table.setItem(r, c, it)
        if r == 0:
            self.table.selectRow(0)
        self.status.setText(tr("{n} fluxo(s) detectado(s).", n=len(self.media)))

    def _selected(self) -> SniffedMedia | None:
        rows = self.table.selectionModel().selectedRows()
        return self.media[rows[0].row()] if rows else None

    def _copy(self) -> None:
        m = self._selected()
        if m:
            QGuiApplication.clipboard().setText(m.url)

    def _stop(self) -> None:
        self.status.setText(tr("Encerrando navegador…"))
        self.worker.stop.set()

    def _download(self) -> None:
        m = self._selected()
        if not m:
            return
        if self.drm:
            answer = QMessageBox.question(
                self, tr("Conteúdo protegido por DRM"),
                tr("O player desta página reproduz o vídeo com proteção DRM ({d}). O fluxo é criptografado: o "
                   "download vai falhar e o arquivo não pode ser convertido.\n\nEnviar para a fila mesmo assim?", d=self.drm),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._pending = m
        if self.worker.isRunning():
            self.status.setText(tr("Encerrando navegador para exportar os cookies da sessão…"))
            self.dl_btn.setEnabled(False)
            self.worker.stop.set()
        else:
            self._emit_pending()

    def _on_done(self, cookies, error: str) -> None:
        self._cookies = cookies
        self.dl_btn.setEnabled(True)
        if error:
            self.status.setText(error.splitlines()[0])
            self.stop_btn.setEnabled(False)
            return
        self.status.setText(tr("Navegador fechado.") if not self._pending else tr("Iniciando download…"))
        self.stop_btn.setEnabled(False)
        if self._pending:
            self._emit_pending()

    def _emit_pending(self) -> None:
        if self._pending:
            self.downloadRequested.emit(self._pending, self._cookies)
            self._pending = None
            self.accept()

    def closeEvent(self, e) -> None:  # noqa: N802, ANN001
        self.worker.stop.set()
        self.worker.wait(5000)
        super().closeEvent(e)

    def reject(self) -> None:
        self.worker.stop.set()
        self.worker.wait(5000)
        super().reject()
