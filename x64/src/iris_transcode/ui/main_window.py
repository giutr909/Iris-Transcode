"""Main window: sidebar navigation + pages, system-tray icon and close-to-background."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.jobs import DONE, FAILED, QUEUED, RUNNING
from ..core.paths import is_frozen
from ..i18n import tr
from .context import AppContext
from .convert_page import ConvertPage
from .download_page import DownloadPage
from .queue_page import QueuePage
from .settings_page import SettingsPage


class MainWindow(QMainWindow):
    """Main window: sidebar, pages, tray icon and the minimise-to-background behaviour."""
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._quitting = False  # True: closeEvent really closes (quit / window rebuilt)
        self._notified_tray = False
        self.setWindowTitle(f"Iris Transcode {__version__}")
        self.resize(1180, 780)
        self.setMinimumSize(980, 640)
        self.setAcceptDrops(True)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(190)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 12)
        sl.setSpacing(2)
        brand = QLabel("Iris Transcode")
        brand.setObjectName("brand")
        sub = QLabel(tr("baixar · converter"))
        sub.setObjectName("brandSub")
        sl.addWidget(brand)
        sl.addWidget(sub)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.stack = QStackedWidget()

        self.download = DownloadPage(ctx)
        self.convert = ConvertPage(ctx)
        self.queue = QueuePage(ctx)
        self.settings = SettingsPage(ctx)
        self.download.convert_settings = self.convert.options.get_settings
        self.download.on_submitted = lambda: self.show_page(2)
        self.convert.on_submitted = lambda: self.show_page(2)

        self._nav: list[QPushButton] = []
        for i, (name, page) in enumerate(((tr("Baixar"), self.download), (tr("Converter"), self.convert),
                                          (tr("Fila"), self.queue), (tr("Configurações"), self.settings))):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.show_page(idx))
            self.group.addButton(b)
            sl.addWidget(b)
            self._nav.append(b)
            self.stack.addWidget(page)
        sl.addStretch(1)
        root.addWidget(side)

        # content (banner + stack)
        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        self.banner = QFrame()
        self.banner.setStyleSheet("QFrame { background: #4a2a2a; } QLabel { background: transparent; color: #ffb4b4; }")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(20, 8, 20, 8)
        msg = (tr("FFmpeg embutido não encontrado — reinstale o Iris Transcode.") if is_frozen() else
               tr("FFmpeg não encontrado — rode: python scripts/build.py --tools-only (ou instale o FFmpeg no PATH)."))
        bl.addWidget(QLabel(msg))
        bl.addStretch(1)
        content.addWidget(self.banner)
        content.addWidget(self.stack, 1)
        root.addLayout(content, 1)

        self._build_tray()
        self.show_page(0)
        ctx.capsReady.connect(self._update_banner)
        ctx.jobChanged.connect(self._update_queue_badge)
        ctx.jobChanged.connect(self._notify_job)
        self._update_banner()
        self._update_queue_badge()

    # ------------------------------------------------------------------ tray -- #
    def _build_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QApplication.windowIcon()
        self.tray = QSystemTrayIcon(icon if not icon.isNull() else QIcon(), self)
        self.tray.setToolTip("Iris Transcode")
        menu = QMenu(self)
        show = QAction(tr("Abrir Iris Transcode"), self)
        show.triggered.connect(self.restore)
        queue = QAction(tr("Ver fila"), self)
        queue.triggered.connect(lambda: (self.restore(), self.show_page(2)))
        quit_ = QAction(tr("Sair"), self)
        quit_.triggered.connect(self.quit_app)
        menu.addAction(show)
        menu.addAction(queue)
        menu.addSeparator()
        menu.addAction(quit_)
        self.tray.setContextMenu(menu)
        self._tray_menu = menu
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore()

    def restore(self) -> None:
        """Show the window again (from the tray)."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _hide_to_tray(self) -> None:
        self.hide()
        if self.tray and not self._notified_tray:
            self._notified_tray = True
            self.tray.showMessage("Iris Transcode", tr("O Iris Transcode continua rodando em segundo plano. Clique no ícone para abrir."),
                                  QSystemTrayIcon.MessageIcon.Information, 4000)

    def _notify_job(self, job) -> None:  # noqa: ANN001
        if not self.tray or self.isVisible() or job.status not in (DONE, FAILED):
            return
        if job.status == DONE:
            self.tray.showMessage(tr("Concluído"), job.title, QSystemTrayIcon.MessageIcon.Information, 4000)
        else:
            self.tray.showMessage(f"{tr('Erro')} {job.error_code}".strip(), job.title, QSystemTrayIcon.MessageIcon.Warning, 4000)

    # ----------------------------------------------------------------- pages -- #
    def show_page(self, idx: int) -> None:
        """Switch page: 0 Download, 1 Convert, 2 Queue, 3 Settings."""
        self.stack.setCurrentIndex(idx)
        self._nav[idx].setChecked(True)

    def _update_banner(self) -> None:
        self.banner.setVisible(self.ctx.ffmpeg is None)

    def _update_queue_badge(self, _job=None) -> None:  # noqa: ANN001
        active = sum(1 for j in self.ctx.queue.jobs if j.status in (QUEUED, RUNNING))
        self._nav[2].setText(f"{tr('Fila')} ({active})" if active else tr("Fila"))
        if self.tray:
            self.tray.setToolTip(f"Iris Transcode — {tr('{n} tarefa(s) ativa(s)', n=active)}" if active else "Iris Transcode")

    # drag & drop anywhere → converter
    def dragEnterEvent(self, e: QDragEnterEvent) -> None:  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e: QDropEvent) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.convert.add_files(paths)
            self.show_page(1)

    # ----------------------------------------------------------------- close -- #
    def _ask_close_action(self) -> str | None:
        """Returns "tray", "quit" or None (cancelled); can remember the choice."""
        box = QMessageBox(self)
        box.setWindowTitle(tr("Fechar o Iris Transcode"))
        box.setIcon(QMessageBox.Icon.Question)
        active = sum(1 for j in self.ctx.queue.jobs if not j.finished)
        text = tr("Deseja minimizar o Iris Transcode e continuar rodando em segundo plano, ou sair?")
        if active:
            text += "\n\n" + tr("Há {n} tarefa(s) em andamento — ao sair elas serão canceladas.", n=active)
        box.setText(text)
        tray_btn = box.addButton(tr("Minimizar (segundo plano)"), QMessageBox.ButtonRole.AcceptRole)
        quit_btn = box.addButton(tr("Sair"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(tr("Cancelar"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(tray_btn)
        remember = QCheckBox(tr("Lembrar minha escolha"))
        box.setCheckBox(remember)
        box.exec()
        clicked = box.clickedButton()
        choice = "tray" if clicked is tray_btn else "quit" if clicked is quit_btn else None
        if choice and remember.isChecked():
            self.ctx.config.close_action = choice
            self.ctx.save()
        return choice

    def quit_app(self) -> None:
        """Really quit (cancels running jobs after confirmation)."""
        active = [j for j in self.ctx.queue.jobs if not j.finished]
        if active and self.ctx.config.close_action != "ask":
            self.restore()
            r = QMessageBox.question(self, tr("Sair"), tr("Há {n} tarefa(s) em andamento. Cancelar e sair?", n=len(active)))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.ctx.queue.cancel_all()
        self.ctx.save()
        self._quitting = True
        if self.tray:
            self.tray.hide()
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, e) -> None:  # noqa: N802, ANN001
        if self._quitting:
            e.accept()
            return
        action = self.ctx.config.close_action if self.tray else "quit"
        if action == "ask":
            action = self._ask_close_action()
            if action is None:
                e.ignore()
                return
            if action == "quit":
                self.ctx.queue.cancel_all()
                self.ctx.save()
                self._quitting = True
                if self.tray:
                    self.tray.hide()
                e.accept()
                QApplication.instance().quit()
                return
        if action == "tray":
            e.ignore()
            self.ctx.save()
            self._hide_to_tray()
            return
        # quit
        active = [j for j in self.ctx.queue.jobs if not j.finished]
        if active:
            r = QMessageBox.question(self, tr("Sair"), tr("Há {n} tarefa(s) em andamento. Cancelar e sair?", n=len(active)))
            if r != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.ctx.queue.cancel_all()
        self.ctx.save()
        self._quitting = True
        if self.tray:
            self.tray.hide()
        e.accept()
        QApplication.instance().quit()

    def dispose(self) -> None:
        """Close silently (used when the window is rebuilt, e.g. after a language change)."""
        self._quitting = True
        if self.tray:
            self.tray.hide()
        for sig, slot in ((self.ctx.capsReady, self._update_banner), (self.ctx.jobChanged, self._update_queue_badge),
                          (self.ctx.jobChanged, self._notify_job), (self.ctx.jobChanged, self.queue.on_job)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self.close()
        self.deleteLater()
