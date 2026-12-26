"""Main window: frameless Aurora window with sidebar navigation + pages, system-tray icon and close-to-background."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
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
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.jobs import DONE, FAILED, QUEUED, RUNNING
from ..core.paths import is_frozen
from ..i18n import tr
from . import chrome
from .context import AppContext
from .convert_page import ConvertPage
from .download_page import DownloadPage
from .queue_page import QueuePage
from .settings_page import SettingsPage
from .theme import PALETTES, stylesheet
from .update_dialog import UpdateDialog


class MainWindow(QMainWindow):
    """Main window: sidebar, pages, tray icon and the minimise-to-background behaviour."""
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._quitting = False  # True: closeEvent really closes (quit / window rebuilt)
        self._notified_tray = False
        self._win_icon_applied = False
        self._win_hicons: list[int] = []
        self.setWindowTitle(f"Iris Transcode {__version__}")
        if not QApplication.windowIcon().isNull():
            self.setWindowIcon(QApplication.windowIcon())
        self.resize(1180, 780)
        self.setMinimumSize(980, 640)
        self.setAcceptDrops(True)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)  # own macOS-style title buttons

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
        title_bar = QWidget()  # macOS-style buttons; drag here to move, double-click to maximise
        title_bar.setFixedHeight(44)
        tl = QHBoxLayout(title_bar)
        tl.setContentsMargins(18, 0, 0, 0)
        tl.addWidget(chrome.TrafficLights(self, self.close, self._minimize))
        tl.addStretch(1)
        sl.addWidget(title_bar)
        # logo: icon + block centred in the sidebar, the two lines left-aligned to each other, subtitle centred below
        brand_box = QWidget()
        bb = QVBoxLayout(brand_box)
        bb.setContentsMargins(0, 0, 0, 0)
        bb.setSpacing(4)
        win_icon = QApplication.windowIcon()
        if not win_icon.isNull():
            icon_lb = QLabel()
            icon_lb.setPixmap(win_icon.pixmap(44, 44))
            icon_lb.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            bb.addWidget(icon_lb)
        brand = QLabel("IRIS\nTRANSCODE")
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        sub = QLabel(tr("baixar · converter"))
        sub.setObjectName("brandSub")
        sub.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        bb.addWidget(brand)
        bb.addWidget(sub)
        brand_box.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sl.addWidget(brand_box, 0, Qt.AlignmentFlag.AlignHCenter)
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
        self.theme_btn = QPushButton()  # light / dark switch (saved immediately)
        self.theme_btn.setObjectName("themeToggle")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(lambda: ctx.set_theme("dark" if ctx.config.theme == "light" else "light"))
        sl.addWidget(self.theme_btn)
        root.addWidget(side)

        # content (banner + stack)
        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        drag_strip = QWidget()  # thin drag area above the pages
        drag_strip.setFixedHeight(12)
        content.addWidget(drag_strip)
        self.banner = QFrame()
        self.banner.setStyleSheet("QFrame { background: #4a2a2a; } QLabel { background: transparent; color: #ffb4b4; }")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(20, 8, 20, 8)
        msg = (tr("FFmpeg embutido não encontrado — reinstale o Iris Transcode.") if is_frozen() else
               tr("FFmpeg não encontrado — rode: python scripts/build.py --tools-only (ou instale o FFmpeg no PATH)."))
        bl.addWidget(QLabel(msg))
        bl.addStretch(1)
        content.addWidget(self.banner)

        self.update_banner = QFrame()
        self.update_banner.setStyleSheet(
            "QFrame { background: rgba(106, 79, 214, 0.16); border-bottom: 1px solid rgba(106, 79, 214, 0.35); } "
            "QLabel { background: transparent; }"
        )
        ubl = QHBoxLayout(self.update_banner)
        ubl.setContentsMargins(20, 8, 20, 8)
        self._update_banner_lbl = QLabel()
        ubl.addWidget(self._update_banner_lbl)
        ubl.addStretch(1)
        self._update_open_btn = QPushButton(tr("Ver atualização"))
        self._update_open_btn.setObjectName("primary")
        self._update_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_open_btn.clicked.connect(self._open_update_dialog)
        ubl.addWidget(self._update_open_btn)
        dismiss_btn = QPushButton("×")
        dismiss_btn.setProperty("compact", True)
        dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss_btn.clicked.connect(lambda: self.update_banner.setVisible(False))
        ubl.addWidget(dismiss_btn)
        self.update_banner.setVisible(False)
        content.addWidget(self.update_banner)

        content.addWidget(self.stack, 1)
        root.addLayout(content, 1)

        self._build_tray()
        self.show_page(0)

        # Aurora chrome: painted background, sidebar highlight, soft card shadows, page fade
        self.background = chrome.AuroraBackground(central, ctx.config.theme)
        chrome.FramelessHelper(self, [title_bar, drag_strip, brand, sub])
        chrome.NavPills(side, self._nav)
        self._shadows = [chrome.add_shadow(w, PALETTES[ctx.config.theme]["shadow"])
                         for w in self.findChildren(QFrame, "card")]
        chrome.align_form_labels(self)
        self.stack.currentChanged.connect(lambda i: chrome.fade_in(self.stack.widget(i), chrome.DUR["page"]))
        ctx.themeChanged.connect(self.apply_theme)
        self._update_theme_button()
        QTimer.singleShot(0, lambda: chrome.round_corners(self))
        ctx.capsReady.connect(self._update_banner)
        ctx.jobChanged.connect(self._update_queue_badge)
        ctx.jobChanged.connect(self._notify_job)
        ctx.updateAvailable.connect(self._on_update_available)
        self._update_banner()
        self._update_queue_badge()
        if ctx.latest_update is not None:
            self._on_update_available(ctx.latest_update)
        elif ctx.config.check_updates:
            QTimer.singleShot(2500, lambda: self.ctx.check_updates(manual=False))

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

    # ----------------------------------------------------------------- theme -- #
    def apply_theme(self, theme: str) -> None:
        """Restyle the app for ``theme`` (stylesheet, painted background, shadows, switch label)."""
        QApplication.instance().setStyleSheet(stylesheet(theme))
        self.background.set_theme(theme)
        for eff in self._shadows:
            eff.setColor(chrome.rgba(PALETTES[theme]["shadow"]))
        self._update_theme_button()

    def _update_theme_button(self) -> None:
        dark = self.ctx.config.theme == "dark"
        self.theme_btn.setText(tr("☼  Modo claro") if dark else tr("☾  Modo escuro"))
        self.theme_btn.setToolTip(tr("Alternar entre modo claro e escuro (a escolha fica salva)"))

    # ---------------------------------------------------------------- window -- #
    def showEvent(self, e) -> None:  # noqa: N802, ANN001
        super().showEvent(e)
        if not self._win_icon_applied:
            self._win_icon_applied = True
            self._apply_win32_icon()
        if not e.spontaneous():  # opened / restored by the app: appear smoothly
            self.setWindowOpacity(0.0)
            QTimer.singleShot(0, lambda: chrome.fade_window(self, 1.0, chrome.DUR["window"]))

    def _fade_out(self, then) -> None:  # noqa: ANN001
        """Fade the window out, run ``then`` and make it opaque again (for the next time it shows)."""
        def done() -> None:
            then()
            self.setWindowOpacity(1.0)
        chrome.fade_window(self, 0.0, chrome.DUR["close"], done)

    def _minimize(self) -> None:
        self._fade_out(self.showMinimized)

    def _quit_now(self) -> None:
        self._quitting = True
        if self.tray:
            self.tray.hide()
        self.close()
        QApplication.instance().quit()

    # ----------------------------------------------------------------- pages -- #
    def show_page(self, idx: int) -> None:
        """Switch page: 0 Download, 1 Convert, 2 Queue, 3 Settings."""
        self.stack.setCurrentIndex(idx)
        self._nav[idx].setChecked(True)

    def _update_banner(self) -> None:
        show = self.ctx.ffmpeg is None
        if show and not self.banner.isVisible() and self.isVisible():
            self.banner.setVisible(True)
            chrome.fade_in(self.banner, chrome.DUR["notice"])
        else:
            self.banner.setVisible(show)

    def _on_update_available(self, info) -> None:  # noqa: ANN001
        if info is None:
            return
        self._update_banner_lbl.setText(
            tr("Nova versão disponível: Iris Transcode {v} (assinatura verificada)", v=info.version)
        )
        if not self.update_banner.isVisible() and self.isVisible():
            self.update_banner.setVisible(True)
            chrome.fade_in(self.update_banner, chrome.DUR["notice"])
        else:
            self.update_banner.setVisible(True)

    def _open_update_dialog(self) -> None:
        if self.ctx.latest_update is not None:
            UpdateDialog(self.ctx, self.ctx.latest_update, self).exec()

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

    def _apply_win32_icon(self) -> None:
        """Set WM_SETICON explicitly on Windows so the frameless window always has a crisp taskbar icon."""
        if sys.platform != "win32":
            return
        ico = Path(__file__).resolve().parents[1] / "assets" / "icon.ico"
        if not ico.is_file():
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            hbig = user32.LoadImageW(None, str(ico), 1, 32, 32, 0x0010)
            hsmall = user32.LoadImageW(None, str(ico), 1, 16, 16, 0x0010)
            if hbig:
                user32.SendMessageW(hwnd, 0x0080, 1, hbig)
                self._win_hicons.append(hbig)
            if hsmall:
                user32.SendMessageW(hwnd, 0x0080, 0, hsmall)
                self._win_hicons.append(hsmall)
        except Exception:  # noqa: BLE001
            pass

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
                e.ignore()
                self._fade_out(self._quit_now)
                return
        if action == "tray":
            e.ignore()
            self.ctx.save()
            self._fade_out(self._hide_to_tray)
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
        e.ignore()
        self._fade_out(self._quit_now)

    def dispose(self) -> None:
        """Close silently (used when the window is rebuilt, e.g. after a language change)."""
        self._quitting = True
        if self.tray:
            self.tray.hide()
        for sig, slot in ((self.ctx.capsReady, self._update_banner), (self.ctx.jobChanged, self._update_queue_badge),
                          (self.ctx.jobChanged, self._notify_job), (self.ctx.jobChanged, self.queue.on_job),
                          (self.ctx.themeChanged, self.apply_theme),
                          (self.ctx.updateAvailable, self._on_update_available),
                          (self.ctx.updateCheckFinished, self.settings.on_update_check_finished)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self.close()
        self.deleteLater()
