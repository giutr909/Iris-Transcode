"""Converter page: queue local files and convert them with the options panel."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..core.converter import convert_file
from ..core.ffmpeg import probe
from ..core.jobs import Job
from ..core.presets import settings_summary
from ..core.settings import ConvertSettings
from ..i18n import tr
from .common import FolderPicker, card, label
from .context import AppContext
from .convert_options import ConvertOptions

MEDIA_EXTS = (
    "mp4 m4v mov mkv mxf avi webm ts mts m2ts mpg mpeg vob flv f4v ogg ogv wmv asf gxf lxf dv 3gp "
    "wav aiff aif flac mp3 aac m4a opus jpg jpeg jxl png webp tif tiff bmp dpx exr tga gif"
).split()


def make_convert_job(ctx: AppContext, src: Path, out_dir: Path, settings: ConvertSettings) -> Job:
    """Job that converts ``src`` into ``out_dir`` with ``settings``."""
    def run(job: Job) -> Path:
        if not ctx.ffmpeg:
            raise RuntimeError(tr("FFmpeg não encontrado. Configure em Configurações."))
        return convert_file(job, src, out_dir, settings, ctx.ffmpeg, ctx.caps)

    return Job("convert", src.name, run, source=str(src), encoder=settings_summary(settings))


class FileList(QListWidget):
    """List that accepts dropped files/folders."""

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)

    def dragEnterEvent(self, e) -> None:  # noqa: N802, ANN001
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:  # noqa: N802, ANN001
        e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802, ANN001
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.add_paths(paths)
        e.acceptProposedAction()

    def add_paths(self, paths: list[str]) -> None:
        """Add files (and media files inside folders), skipping duplicates."""
        existing = {self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())}
        for p in paths:
            path = Path(p)
            files = sorted(f for f in path.iterdir() if f.is_file()) if path.is_dir() else [path]
            for f in files:
                if str(f) in existing or (path.is_dir() and f.suffix.lower().lstrip(".") not in MEDIA_EXTS):
                    continue
                it = QListWidgetItem(f.name)
                it.setData(Qt.ItemDataRole.UserRole, str(f))
                it.setToolTip(str(f))
                self.addItem(it)
                existing.add(str(f))

    def paths(self) -> list[Path]:
        """Files currently in the list."""
        return [Path(self.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.count())]


class ConvertPage(QWidget):
    """Converter page: file list (drag & drop), options panel and output folder."""
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_submitted = lambda: None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        root.addWidget(label("Converter", "title"))
        root.addWidget(label("Arraste arquivos de vídeo, áudio ou imagem e escolha o formato de saída.", "subtitle"))

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

        # left: files
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        self.files = FileList()
        self.files.currentItemChanged.connect(self._show_info)
        self.drop_hint = label("Solte arquivos aqui\nou clique em “Adicionar”", "drop")
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ll.addWidget(self.drop_hint)
        ll.addWidget(self.files, 1)
        self.files.hide()
        self.info = label("", "muted", wrap=True)
        ll.addWidget(self.info)
        row = QHBoxLayout()
        add = QPushButton(tr("Adicionar…"))
        add.clicked.connect(self._add)
        rem = QPushButton(tr("Remover"))
        rem.clicked.connect(self._remove)
        clr = QPushButton(tr("Limpar"))
        clr.clicked.connect(self._clear)
        for b in (add, rem, clr):
            b.setProperty("compact", True)  # the three fit in the 240 px file panel
            row.addWidget(b)
        ll.addLayout(row)
        split.addWidget(left)

        # right: options
        self.options = ConvertOptions(ctx)
        self.options.changed.connect(self._remember)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(8, 0, 6, 0)
        hl.addWidget(self.options)
        scroll.setWidget(holder)
        split.addWidget(scroll)
        self._reflow = _PresetReflow(self.options, scroll)
        left.setMinimumWidth(240)
        left.setMaximumWidth(380)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([280, 760])

        # bottom: output + go
        out_card = card(QHBoxLayout())
        ol = out_card.layout()
        ol.setContentsMargins(14, 10, 14, 10)
        ol.addWidget(QLabel(tr("Salvar em:")))
        self.out = FolderPicker(ctx.config.output_dir)
        ol.addWidget(self.out, 1)
        self.same_dir = QCheckBox(tr("Mesma pasta do original"))
        ol.addWidget(self.same_dir)
        self.go = QPushButton(tr("Converter"))
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._start)
        ol.addWidget(self.go)
        root.addWidget(out_card)
        self.same_dir.toggled.connect(lambda c: self.out.setEnabled(not c))

    # ----------------------------------------------------------------- files -- #
    def add_files(self, paths: list[str]) -> None:
        """Add files/folders to the list."""
        self.files.add_paths(paths)
        self._refresh_list()

    def _refresh_list(self) -> None:
        has = self.files.count() > 0
        self.files.setVisible(has)
        self.drop_hint.setVisible(not has)

    def _add(self) -> None:
        patterns = " ".join(f"*.{e}" for e in MEDIA_EXTS)
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Adicionar arquivos"), "", f"{tr('Mídia')} ({patterns});;{tr('Todos os arquivos')} (*.*)")
        if paths:
            self.add_files(paths)

    def _remove(self) -> None:
        for it in self.files.selectedItems():
            self.files.takeItem(self.files.row(it))
        self._refresh_list()

    def _clear(self) -> None:
        self.files.clear()
        self.info.setText("")
        self._refresh_list()

    def _show_info(self, cur: QListWidgetItem | None) -> None:
        if not cur or not self.ctx.ffmpeg:
            self.info.setText("")
            return
        info = probe(cur.data(Qt.ItemDataRole.UserRole), self.ctx.ffmpeg)
        self.info.setText(info.summary() if info else tr("Não foi possível ler o arquivo."))

    def _remember(self) -> None:
        self.ctx.config.last_convert = self.options.get_settings().to_dict()

    # ----------------------------------------------------------------- run ---- #
    def _start(self) -> None:
        if not self.ctx.ffmpeg:
            QMessageBox.warning(self, tr("FFmpeg"), tr("FFmpeg não encontrado. Instale ou configure em Configurações."))
            return
        paths = self.files.paths()
        if not paths:
            QMessageBox.information(self, tr("Converter"), tr("Adicione ao menos um arquivo."))
            return
        errors = self.options.validation_errors()
        if errors:
            QMessageBox.warning(self, tr("Configuração inválida"), "\n".join(errors))
            return
        settings = self.options.get_settings()
        self.ctx.config.last_convert = settings.to_dict()
        if not self.same_dir.isChecked():
            self.ctx.config.output_dir = self.out.path() or self.ctx.config.output_dir
        self.ctx.save()
        for p in paths:
            out_dir = p.parent if self.same_dir.isChecked() else Path(self.out.path())
            self.ctx.submit(make_convert_job(self.ctx, p, out_dir, settings))
        self.on_submitted()


class _PresetReflow(QObject):
    """Moves the presets box below “Vídeo / Áudio | Sequência | Imagem” when both do not fit side by side."""

    def __init__(self, opts, area: QScrollArea) -> None:  # noqa: ANN001
        super().__init__(opts)
        self.opts, self.area = opts, area
        root = opts.layout()
        self.top = root.itemAt(0).layout()
        self.row2 = QHBoxLayout()
        root.insertLayout(1, self.row2)
        self.wrapped = False
        area.viewport().installEventFilter(self)
        QTimer.singleShot(0, self.reflow)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        if ev.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self.reflow)
        return False

    def reflow(self) -> None:
        o = self.opts
        free = self.area.viewport().width() - 16  # margins of the options holder
        need = (o.kind.sizeHint().width() + o.preset.minimumSizeHint().width()
                + o.preset_menu_btn.sizeHint().width() + 3 * self.top.spacing() + 24)
        wrap = free < need
        if wrap == self.wrapped:
            return
        self.wrapped = wrap
        dest = self.row2 if wrap else self.top
        for w in (o.preset, o.preset_menu_btn):
            dest.addWidget(w, 1 if (w is o.preset and wrap) else 0)
