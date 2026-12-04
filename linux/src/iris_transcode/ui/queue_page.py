"""Queue page: live progress of downloads and conversions, with a right-click menu per item."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.jobs import CANCELLED, DONE, FAILED, QUEUED, RUNNING, Job
from ..i18n import tr
from .common import label
from .context import AppContext
from .theme import PALETTES, QUEUE_ROW_STEPS

_STATUS = {QUEUED: "Na fila", RUNNING: "Em andamento", DONE: "Concluído", FAILED: "Erro", CANCELLED: "Cancelado"}
_KIND = {"download": "Download", "convert": "Conversão"}
_ID_ROLE = Qt.ItemDataRole.UserRole
# share of the table width per column (Tipo, Título, Estado, Progresso, Velocidade, Codificador)
_COL_SHARE = (0.10, 0.22, 0.14, 0.17, 0.11, 0.26)
_SHORT_COLS = (0, 4)  # Tipo and Velocidade: never shorter than their longest text
_FAILED = (FAILED, CANCELLED)  # the whole row and its bar turn red


def _show_items_dbus(path: Path) -> bool:
    """Ask the file manager to open the folder with the file selected (freedesktop ``FileManager1``:
    Nautilus, Dolphin, Nemo, Caja, Thunar...). False if no file manager answers."""
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
    except ImportError:
        return False
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    iface = QDBusInterface("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                           "org.freedesktop.FileManager1", bus)
    if not iface.isValid():
        return False
    reply = iface.call("ShowItems", [QUrl.fromLocalFile(str(path)).toString()], "")
    return reply.type() != QDBusMessage.MessageType.ErrorMessage


def open_in_folder(path: Path) -> None:
    """Show the file selected in the file manager (or just open its folder)."""
    if path.is_file() and _show_items_dbus(path):
        return
    target = path if path.is_dir() else path.parent
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))


def play_file(path: Path) -> None:
    """Open the file with the system's default player."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class QueuePage(QWidget):
    """Queue page: progress table, right-click menu (Play, Show, Pause/Resume, Restart, Cancel, Clear)."""
    COLS = ["Tipo", "Título", "Estado", "Progresso", "Velocidade", "Codificador"]

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._jobs: dict[int, Job] = {}
        self._restart_after: set[int] = set()  # running jobs to resubmit once they stop

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(12)
        root.addWidget(label("Fila", "title"))
        root.addWidget(label("Acompanhe downloads e conversões em andamento. Clique com o botão direito para mais opções.",
                             "subtitle"))

        bar = QHBoxLayout()
        self.cancel_btn = QPushButton(tr("Cancelar selecionado"))
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.clicked.connect(lambda: self._cancel(self._selected()))
        self.open_btn = QPushButton(tr("Mostrar arquivo"))
        self.open_btn.clicked.connect(lambda: self._reveal(self._selected()))
        self.clear_err_btn = QPushButton(tr("Limpar erros"))
        self.clear_err_btn.clicked.connect(self._clear_errors)
        self.clear_btn = QPushButton(tr("Limpar concluídos"))
        self.clear_btn.clicked.connect(self._clear)
        for b in (self.cancel_btn, self.open_btn):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(self.clear_err_btn)
        bar.addWidget(self.clear_btn)
        root.addLayout(bar)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in self.COLS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout = _QueueLayout(self.table, self._jobs, lambda: ctx.config.theme)
        ctx.themeChanged.connect(lambda _t: self._layout.refresh())
        self.table.itemDoubleClicked.connect(self._double_clicked)
        root.addWidget(self.table, 1)
        self.empty = label("Nada na fila ainda.", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty)

        ctx.jobChanged.connect(self.on_job)
        for job in list(ctx.queue.jobs):  # page rebuilt (e.g. language change): show what is already queued
            self.on_job(job)

    # ------------------------------------------------------------------ rows -- #
    def _row_of(self, job_id: int) -> int:
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it is not None and it.data(_ID_ROLE) == job_id:
                return r
        return -1

    def on_job(self, job: Job) -> None:
        """Add or refresh the row of a job (connected to ``AppContext.jobChanged``)."""
        row = self._row_of(job.id)
        if row < 0:
            if job.id not in self._jobs and job.finished and job not in self.ctx.queue.jobs:
                return  # stale notification for a job that was already cleared
            row = self.table.rowCount()
            self.table.insertRow(row)
            self._jobs[job.id] = job
            for c in (0, 1, 2, 4, 5):
                self.table.setItem(row, c, QTableWidgetItem())
            pb = QProgressBar()
            pb.setRange(0, 1000)
            self.table.setCellWidget(row, 3, pb)
            self.table.item(row, 0).setText(tr(_KIND.get(job.kind, job.kind)))
            self.table.item(row, 0).setData(_ID_ROLE, job.id)
        self.empty.setVisible(False)
        title = self.table.item(row, 1)
        if title.text() != job.title:  # downloads started without analysis get their real title later
            title.setText(job.title)
            title.setToolTip(job.title)
        state = tr(_STATUS[job.status])
        if job.paused:
            state = tr("Pausado")
        elif job.status == RUNNING and job.message:
            state = job.message
        elif job.status == FAILED and job.error_code:
            state = f"{tr('Erro')} {job.error_code}"
        it = self.table.item(row, 2)
        it.setText(state[:40])
        it.setToolTip(job.error or job.message)
        pb: QProgressBar = self.table.cellWidget(row, 3)  # type: ignore[assignment]
        pb.setValue(int(job.progress * 1000))
        pb.setFormat(f"{job.progress * 100:.0f}%")
        self.table.item(row, 4).setText(job.speed)
        enc = self.table.item(row, 5)
        if enc.text() != job.encoder:
            enc.setText(job.encoder)
            enc.setToolTip(job.encoder)
        if job.finished and job.id in self._restart_after:
            self._restart_after.discard(job.id)
            self._resubmit(job)

    def _remove_rows(self, jobs: list[Job]) -> None:
        for job in jobs:
            row = self._row_of(job.id)
            if row >= 0:
                self.table.removeRow(row)
            self._jobs.pop(job.id, None)
            self.ctx.queue.remove(job)
        self.empty.setVisible(self.table.rowCount() == 0)

    # ------------------------------------------------------------- selection -- #
    def _selected_jobs(self) -> list[Job]:
        out = []
        for idx in self.table.selectionModel().selectedRows():
            it = self.table.item(idx.row(), 0)
            job = self._jobs.get(it.data(_ID_ROLE)) if it else None
            if job:
                out.append(job)
        return out

    def _selected(self) -> Job | None:
        jobs = self._selected_jobs()
        return jobs[0] if jobs else None

    # --------------------------------------------------------------- actions -- #
    def _context_menu(self, pos: QPoint) -> None:
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
        if not self.table.item(row, 0).isSelected():
            self.table.clearSelection()
            self.table.selectRow(row)
        jobs = self._selected_jobs()
        if not jobs:
            return
        first = jobs[0]
        has_file = bool(first.output and Path(first.output).exists())
        menu = QMenu(self)
        a_play = menu.addAction(tr("▶  Play"))
        a_play.setEnabled(has_file and first.status == DONE)
        a_show = menu.addAction(tr("Mostrar na pasta"))
        a_show.setEnabled(bool(first.output))
        menu.addSeparator()
        # Pause / Resume: one entry that follows the current state of the (first) selected item
        if first.paused:
            a_toggle = menu.addAction(tr("Retomar"))
            a_toggle.setEnabled(any(j.can_resume for j in jobs))
        else:
            a_toggle = menu.addAction(tr("Pausar"))
            a_toggle.setEnabled(any(j.can_pause for j in jobs))
        a_restart = menu.addAction(tr("Reiniciar"))
        a_restart.setEnabled(any(j.status != QUEUED for j in jobs))
        menu.addSeparator()
        a_cancel = menu.addAction(tr("Cancelar"))
        a_cancel.setEnabled(any(not j.finished for j in jobs))
        menu.addSeparator()
        a_clear = menu.addAction(tr("Limpar"))
        a_clear.setEnabled(any(j.finished for j in jobs))
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is a_play:
            play_file(Path(first.output))
        elif chosen is a_show:
            self._reveal(first)
        elif chosen is a_toggle:
            for j in jobs:
                (j.resume if first.paused else j.pause)()
        elif chosen is a_restart:
            for j in jobs:
                self._restart(j)
        elif chosen is a_cancel:
            for j in jobs:
                self._cancel(j)
        elif chosen is a_clear:
            self._remove_rows([j for j in jobs if j.finished])

    def _cancel(self, job: Job | None) -> None:
        if job and not job.finished:
            self._restart_after.discard(job.id)
            job.cancel()

    def _reveal(self, job: Job | None) -> None:
        if job and job.output:
            open_in_folder(Path(job.output))

    def _restart(self, job: Job) -> None:
        if job.status == QUEUED:
            return
        if job.finished:
            self._resubmit(job)
        else:  # running: stop it first, resubmit when it reports it has stopped
            self._restart_after.add(job.id)
            job.cancel()

    def _resubmit(self, job: Job) -> None:
        self._remove_rows([job])
        self.ctx.submit(job.fresh_copy())

    def _double_clicked(self, _item) -> None:  # noqa: ANN001
        job = self._selected()
        if not job:
            return
        if job.status == DONE and job.output and Path(job.output).exists():
            play_file(Path(job.output))
        elif job.error or job.output:
            QMessageBox.information(self, job.title, job.error or tr("Arquivo gerado:\n{p}", p=job.output))

    def _clear(self) -> None:
        self._remove_rows([j for j in self._jobs.values() if j.status in (DONE, CANCELLED)])

    def _clear_errors(self) -> None:
        self._remove_rows([j for j in self._jobs.values() if j.status == FAILED])


class _QueueLayout(QObject):
    """Keeps the queue table readable at any window size.

    * columns always fill the table width (no sideways scrolling), in the proportions of ``_COL_SHARE``;
      no column gets narrower than its longest word (Tipo / Velocidade: their longest text);
    * header and cell texts are centred; rows grow in 18 px steps so wrapped text is never elided, and
      the progress bar stays vertically centred (QSS margin per ``row`` property);
    * failed or cancelled tasks: the whole row text and the bar turn red.
    """

    def __init__(self, table: QTableWidget, jobs: dict, theme) -> None:  # noqa: ANN001
        super().__init__(table)
        self.t, self.jobs, self.theme = table, jobs, theme
        hh = table.horizontalHeader()
        hh.setStretchLastSection(False)
        for c in range(table.columnCount()):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setWordWrap(True)
        table.setShowGrid(False)
        table.viewport().installEventFilter(self)
        self.timer = QTimer(self, singleShot=True, interval=60)
        self.timer.timeout.connect(self.refresh)
        m = table.model()
        for sig in (m.rowsInserted, m.rowsRemoved, m.dataChanged):
            sig.connect(lambda *_a: self.timer.isActive() or self.timer.start())
        QTimer.singleShot(0, self.refresh)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        if ev.type() == QEvent.Type.Resize:
            self.refresh()
        return False

    def _min_width(self, c: int, whole: bool) -> int:
        fm = self.t.fontMetrics()
        head = self.t.horizontalHeaderItem(c)
        texts = [self.t.item(r, c).text() for r in range(self.t.rowCount()) if self.t.item(r, c) is not None]
        if not whole:
            texts = [w for t in texts for w in t.split()]
        return max([fm.horizontalAdvance(head.text() if head else "")] + [fm.horizontalAdvance(t) for t in texts]) + 34

    def _widths(self) -> list[int]:
        total, n = self.t.viewport().width(), self.t.columnCount()
        share = list(_COL_SHARE[:n]) if n <= len(_COL_SHARE) else [1 / n] * n
        minimum = [self._min_width(c, c in _SHORT_COLS) for c in range(n)]
        if n > 3:
            minimum[3] = max(minimum[3], 120)  # progress bar stays readable
        fixed: set[int] = set()
        while True:  # columns that would fall below their minimum get it; the rest is shared again
            rest = total - sum(minimum[c] for c in fixed)
            weight = sum(share[c] for c in range(n) if c not in fixed) or 1
            new = {c for c in range(n) if c not in fixed and rest * share[c] / weight < minimum[c]}
            if not new:
                break
            fixed |= new
        free = [c for c in range(n) if c not in fixed]
        widths, used = [0] * n, 0
        for c in range(n):
            if c in fixed:
                widths[c] = minimum[c]
            elif free and c == free[-1]:
                widths[c] = total - used - sum(minimum[x] for x in fixed if x > c)
            else:
                widths[c] = int(rest * share[c] / weight)
            used += widths[c]
        return widths

    def _failed(self, row: int) -> bool:
        it = self.t.item(row, 0)
        job = self.jobs.get(it.data(_ID_ROLE)) if it is not None else None
        return getattr(job, "status", "") in _FAILED

    def refresh(self) -> None:
        widths = self._widths()
        for c, w in enumerate(widths):
            self.t.setColumnWidth(c, w)
        centre = Qt.AlignmentFlag.AlignCenter
        wrap = int(centre) | int(Qt.TextFlag.TextWordWrap)
        fm = self.t.fontMetrics()
        red = QBrush(QColor(PALETTES.get(self.theme(), PALETTES["light"])["failed"]))
        for r in range(self.t.rowCount()):
            failed = self._failed(r)
            height = 44
            for c in range(self.t.columnCount()):
                it = self.t.item(r, c)
                if it is None:
                    continue
                if it.textAlignment() != int(centre):
                    it.setTextAlignment(centre)
                brush = red if failed else QBrush()
                if it.foreground() != brush:
                    it.setForeground(brush)
                box = fm.boundingRect(QRect(0, 0, max(20, widths[c] - 36), 10000), wrap, it.text())
                height = max(height, box.height() + 18)
            step = min(QUEUE_ROW_STEPS - 1, -(-(height - 44) // 18))
            self.t.setRowHeight(r, 44 + 18 * step)
            pb = self.t.cellWidget(r, 3)
            if pb is None:
                continue
            if bool(pb.property("failed")) != failed or pb.property("row") != step:
                pb.setProperty("failed", failed)
                pb.setProperty("row", step)
                pb.style().unpolish(pb)
                pb.style().polish(pb)
