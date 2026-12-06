"""Conversion options panel: container, codecs, quality, colour, audio, images."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.builder import RGB_ONLY, BuildError, build_convert, output_extension, validate
from ..core.presetio import PresetFileError, UserPreset, export_presets, import_presets
from ..core.presets import (
    AUDIO_CODECS,
    CHANNELS,
    CHROMAS,
    COLOR_RANGES,
    COLOR_SPACES,
    CONTAINERS,
    DEPTH_LABELS,
    FRAME_RATES,
    IMAGE_FORMATS,
    RATE_MODES,
    RESOLUTIONS,
    SAMPLE_RATES,
    SCANS,
    SPEEDS,
    TONEMAPS,
    VIDEO_CODECS,
    find_option,
    scan_choices,
    suggest_bitrate_kbps,
)
from ..core.settings import ConvertSettings, quick_presets
from ..i18n import tr
from .chrome import FadeLabel, wrap_long_checkboxes
from .common import Segmented, fill_combo, select_data, set_item_enabled
from .context import AppContext


class SliderSpin(QWidget):
    """Slider + spin box kept in sync."""

    valueChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.spin = QSpinBox()
        self.spin.setFixedWidth(90)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def _from_slider(self, v: int) -> None:
        with QSignalBlocker(self.spin):
            self.spin.setValue(v)
        self.valueChanged.emit(v)

    def _from_spin(self, v: int) -> None:
        with QSignalBlocker(self.slider):
            self.slider.setValue(v)
        self.valueChanged.emit(v)

    def set_range(self, lo: int, hi: int) -> None:
        with QSignalBlocker(self.slider), QSignalBlocker(self.spin):
            self.slider.setRange(lo, hi)
            self.spin.setRange(lo, hi)

    def set_value(self, v: int) -> None:
        with QSignalBlocker(self.slider), QSignalBlocker(self.spin):
            self.slider.setValue(v)
            self.spin.setValue(v)

    def value(self) -> int:
        return self.spin.value()


def _form() -> QFormLayout:
    f = QFormLayout()
    f.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    f.setHorizontalSpacing(16)
    f.setVerticalSpacing(10)
    f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)  # narrow window: label goes above its field
    return f


def _page(form: QFormLayout | QVBoxLayout) -> QWidget:
    w = QWidget()
    w.setObjectName("tabPage")
    w.setLayout(form)
    form.setContentsMargins(18, 16, 18, 16)
    return w


class ConvertOptions(QWidget):
    """The Converter options panel (format, video, audio, image, colour) and its presets menu."""
    changed = Signal()

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._busy = 0
        self._build()
        self.ctx.capsReady.connect(self.refresh_availability)
        self.ctx.gpuReady.connect(self._update_preview)  # GPU / CPU notes depend on Settings → Renderização
        self.ctx.configChanged.connect(self._update_preview)
        self.set_settings(ctx.config.convert_settings())

    # ------------------------------------------------------------------ UI -- #
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        top = QHBoxLayout()
        self.kind = Segmented([("media", "Vídeo / Áudio"), ("sequence", "Sequência de imagens"), ("image", "Imagem")])
        self.kind.changed.connect(lambda _k: self._on_kind())
        self.preset = QComboBox()
        self.preset.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset.setMinimumContentsLength(10)
        self._presets = quick_presets()
        self.preset.activated.connect(self._apply_preset)
        self.preset_menu_btn = QToolButton()
        self.preset_menu_btn.setText("…")
        self.preset_menu_btn.setToolTip(tr("Salvar, importar ou exportar predefinições (XML)"))
        self.preset_menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.preset_menu_btn)
        menu.addAction(tr("Salvar configuração atual como predefinição…"), self.save_current_preset)
        menu.addSeparator()
        menu.addAction(tr("Importar predefinições (XML)…"), self.import_xml)
        menu.addAction(tr("Exportar predefinições (XML)…"), self.export_xml)
        menu.addSeparator()
        menu.addAction(tr("Excluir predefinição salva…"), self.delete_preset)
        self.preset_menu_btn.setMenu(menu)
        top.addWidget(self.kind)
        top.addStretch(1)
        top.addWidget(self.preset)
        top.addWidget(self.preset_menu_btn)
        root.addLayout(top)
        self._fill_presets()

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_video_tab()
        self._build_audio_tab()
        self._build_image_tab()
        self._build_color_tab()
        self.issues = FadeLabel()
        self.issues.setObjectName("warn")
        self.issues.setWordWrap(True)
        root.addWidget(self.issues)
        # narrow window: boxes may shrink (long items are elided), long check boxes take two lines
        for c in self.findChildren(QComboBox):
            if c is not self.preset:
                c.setMinimumContentsLength(min(c.minimumContentsLength(), 6))
        wrap_long_checkboxes(self)
        for b in self.kind.findChildren(QPushButton):
            b.setProperty("compact", True)

    def _combo(self, handler=None) -> QComboBox:
        c = QComboBox()
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(6)
        if handler:
            c.currentIndexChanged.connect(lambda _i: None if self._busy else handler())
        return c

    def _build_video_tab(self) -> None:
        f = _form()
        self.v_form = f
        self.container = self._combo(self._on_container)
        fill_combo(self.container, [(c.key, c.label) for c in CONTAINERS.values()])
        self.extension = self._combo(self._emit)
        ext_row = QHBoxLayout()
        ext_row.addWidget(self.container, 1)
        ext_row.addWidget(self.extension)
        self.ext_wrap = QWidget()
        self.ext_wrap.setLayout(ext_row)
        ext_row.setContentsMargins(0, 0, 0, 0)
        f.addRow(tr("Formato (contêiner)"), self.ext_wrap)

        self.vcodec = self._combo(self._on_vcodec)
        f.addRow(tr("Codec de vídeo"), self.vcodec)
        self.profile = self._combo(self._on_profile)
        f.addRow(tr("Perfil"), self.profile)

        self.resolution = self._combo(self._on_resolution)
        fill_combo(self.resolution, [(k, label) for k, label, _h, _fx in RESOLUTIONS])
        f.addRow(tr("Resolução"), self.resolution)
        self.custom_w, self.custom_h = QSpinBox(), QSpinBox()
        for sp in (self.custom_w, self.custom_h):
            sp.setRange(0, 16384)
            sp.setSpecialValueText(tr("auto"))
            sp.valueChanged.connect(lambda _v: None if self._busy else self._on_resolution())
        self.fit = self._combo(self._emit)
        fill_combo(self.fit, [("fit", "Ajustar (barras)"), ("crop", "Cortar"), ("stretch", "Esticar")])
        cust = QHBoxLayout()
        cust.setContentsMargins(0, 0, 0, 0)
        for w in (self.custom_w, QLabel(tr("×")), self.custom_h, self.fit):
            cust.addWidget(w)
        self.custom_wrap = QWidget()
        self.custom_wrap.setLayout(cust)
        f.addRow(tr("Tamanho / enquadramento"), self.custom_wrap)

        self.fps = self._combo(self._emit)
        fill_combo(self.fps, FRAME_RATES)
        f.addRow(tr("Taxa de quadros (fps)"), self.fps)
        self.scan = self._combo(self._emit)
        fill_combo(self.scan, SCANS)
        self.scan.setToolTip(tr(
            "Progressiva: quadros inteiros (web, computador, celular). Entrelaçada: dois campos por quadro, para "
            "broadcast/TV — ex.: 1080i50 = 25 quadros (50 campos) por segundo. Origens entrelaçadas são desentrelaçadas "
            "automaticamente quando a saída é progressiva."
        ))
        f.addRow(tr("Varredura"), self.scan)

        self.rate = self._combo(self._on_rate)
        f.addRow(tr("Controle de taxa"), self.rate)
        self.quality = SliderSpin()
        self.quality.valueChanged.connect(lambda _v: None if self._busy else self._emit())
        self.quality_label = QLabel(tr("Qualidade"))
        f.addRow(self.quality_label, self.quality)
        self.bitrate = QSpinBox()
        self.bitrate.setRange(50, 2_000_000)
        self.bitrate.setSingleStep(250)
        self.bitrate.setSuffix(" kbps")
        self.bitrate.setValue(8000)
        self.bitrate.valueChanged.connect(lambda _v: None if self._busy else self._emit())
        self.bitrate_auto = QCheckBox(tr("Auto"))
        self.bitrate_auto.setChecked(True)
        self.bitrate_auto.toggled.connect(lambda _c: None if self._busy else self._on_resolution())
        br = QHBoxLayout()
        br.setContentsMargins(0, 0, 0, 0)
        br.addWidget(self.bitrate, 1)
        br.addWidget(self.bitrate_auto)
        self.bitrate_wrap = QWidget()
        self.bitrate_wrap.setLayout(br)
        f.addRow(tr("Taxa de bits do vídeo"), self.bitrate_wrap)

        self.speed = self._combo(self._emit)
        fill_combo(self.speed, [(o.value, o.label) for o in SPEEDS], "medium")
        f.addRow(tr("Velocidade / compressão"), self.speed)

        self.color_model = self._combo(self._on_pixel)
        fill_combo(self.color_model, [("yuv", "YUV"), ("rgb", "RGB")])
        f.addRow(tr("Modelo de cor"), self.color_model)
        self.chroma = self._combo(self._emit)
        f.addRow(tr("Subamostragem de croma"), self.chroma)
        self.depth = self._combo(self._emit)
        f.addRow(tr("Profundidade de cor"), self.depth)
        self.alpha = QCheckBox(tr("Preservar canal alfa (transparência)"))
        self.alpha.toggled.connect(lambda _c: None if self._busy else self._on_pixel())
        f.addRow("", self.alpha)

        self.note = QLabel()
        self.note.setObjectName("warn")
        self.note.setWordWrap(True)
        f.addRow("", self.note)
        self.tabs.addTab(_page(f), tr("Formato e vídeo"))

    def _build_audio_tab(self) -> None:
        f = _form()
        self.a_form = f
        self.acodec = self._combo(self._on_acodec)
        f.addRow(tr("Codec de áudio"), self.acodec)
        self.abitrate = QSpinBox()
        self.abitrate.setRange(16, 1536)
        self.abitrate.setSuffix(" kbps")
        self.abitrate.valueChanged.connect(lambda _v: None if self._busy else self._emit())
        f.addRow(tr("Taxa de bits do áudio"), self.abitrate)
        self.srate = self._combo(self._emit)
        fill_combo(self.srate, SAMPLE_RATES)
        f.addRow(tr("Taxa de amostragem"), self.srate)
        self.channels = self._combo(self._emit)
        fill_combo(self.channels, CHANNELS)
        f.addRow(tr("Canais"), self.channels)
        self.all_tracks = QCheckBox(tr("Manter todas as faixas de áudio"))
        self.all_tracks.toggled.connect(lambda _c: None if self._busy else self._emit())
        f.addRow("", self.all_tracks)
        self.anote = QLabel()
        self.anote.setObjectName("warn")
        self.anote.setWordWrap(True)
        f.addRow("", self.anote)
        self.tabs.addTab(_page(f), tr("Áudio"))

    def _build_image_tab(self) -> None:
        f = _form()
        self.i_form = f
        self.img_format = self._combo(self._on_img_format)
        fill_combo(self.img_format, [(k, v.label) for k, v in IMAGE_FORMATS.items()], "png")
        f.addRow(tr("Formato da imagem"), self.img_format)
        self.img_quality = SliderSpin()
        self.img_quality.valueChanged.connect(lambda _v: None if self._busy else self._emit())
        self.img_quality_label = QLabel(tr("Qualidade"))
        f.addRow(self.img_quality_label, self.img_quality)
        self.img_comp = self._combo(self._emit)
        self.img_comp_label = QLabel(tr("Compressão"))
        f.addRow(self.img_comp_label, self.img_comp)
        self.img_depth = self._combo(self._emit)
        f.addRow(tr("Profundidade de cor"), self.img_depth)
        self.img_alpha = QCheckBox(tr("Preservar canal alfa"))
        self.img_alpha.toggled.connect(lambda _c: None if self._busy else self._emit())
        f.addRow("", self.img_alpha)
        self.img_res = self._combo(self._on_img_res)
        fill_combo(self.img_res, [(k, label) for k, label, _h, _fx in RESOLUTIONS if k != "custom"])
        f.addRow(tr("Resolução"), self.img_res)
        self.img_fps = self._combo(self._emit)
        fill_combo(self.img_fps, FRAME_RATES)
        self.img_fps_label = QLabel(tr("Quadros por segundo"))
        f.addRow(self.img_fps_label, self.img_fps)
        self.img_start = QSpinBox()
        self.img_start.setRange(0, 999999)
        self.img_start.setValue(1)
        self.img_start.valueChanged.connect(lambda _v: None if self._busy else self._emit())
        self.img_start_label = QLabel(tr("Primeiro número"))
        f.addRow(self.img_start_label, self.img_start)
        self.inote = QLabel()
        self.inote.setObjectName("warn")
        self.inote.setWordWrap(True)
        f.addRow("", self.inote)
        self.tabs.addTab(_page(f), tr("Imagem"))

    def _build_color_tab(self) -> None:
        f = _form()
        self.cspace = self._combo(self._emit)
        fill_combo(self.cspace, COLOR_SPACES)
        f.addRow(tr("Espaço de cor"), self.cspace)
        self.crange = self._combo(self._emit)
        fill_combo(self.crange, COLOR_RANGES)
        f.addRow(tr("Níveis de cor"), self.crange)
        self.tonemap = QCheckBox(tr("Converter HDR → SDR (tone mapping) quando a origem for HDR"))
        self.tonemap.toggled.connect(lambda _c: None if self._busy else self._emit())
        f.addRow("", self.tonemap)
        self.tm_algo = self._combo(self._emit)
        fill_combo(self.tm_algo, TONEMAPS)
        f.addRow(tr("Algoritmo de tone mapping"), self.tm_algo)
        hint = QLabel(tr(
            "Conversão de cor usa o filtro zscale (libzimg). Rec.709 / Rec.2020 / DCI-P3 (P3-D65) / sRGB definem "
            "primárias, transferência e matriz; 'Limited' = 16–235, 'Full' = 0–255."
        ))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        f.addRow("", hint)
        self.tabs.addTab(_page(f), tr("Cor"))

    # ------------------------------------------------------------ handlers -- #
    def _emit(self) -> None:
        if self._busy:
            return
        self._update_preview()
        self.changed.emit()

    def _apply_preset(self, index: int) -> None:
        key = self.preset.itemData(index) or ""
        if key.startswith("q:"):
            self.set_settings(self._presets[int(key[2:])].settings)
        elif key.startswith("u:"):
            self.set_settings(self.user_presets()[int(key[2:])].settings)
        with QSignalBlocker(self.preset):
            self.preset.setCurrentIndex(0)

    # ------------------------------------------------------------ presets -- #
    def user_presets(self) -> list[UserPreset]:
        """Presets saved by the user."""
        return [UserPreset.from_dict(d) for d in self.ctx.config.user_presets]

    def _store_user_presets(self, presets: list[UserPreset]) -> None:
        self.ctx.config.user_presets = [p.to_dict() for p in presets]
        self.ctx.save()
        self._fill_presets()

    def _fill_presets(self) -> None:
        with QSignalBlocker(self.preset):
            self.preset.clear()
            self.preset.addItem(tr("Predefinições…"), "")
            for i, p in enumerate(self._presets):
                self.preset.addItem(tr(p.name), f"q:{i}")
                self.preset.setItemData(self.preset.count() - 1, tr(p.description), Qt.ItemDataRole.ToolTipRole)
            mine = self.user_presets()
            if mine:
                self.preset.insertSeparator(self.preset.count())
                for i, p in enumerate(mine):
                    self.preset.addItem("★ " + p.name, f"u:{i}")
                    self.preset.setItemData(self.preset.count() - 1, p.description, Qt.ItemDataRole.ToolTipRole)
            self.preset.setCurrentIndex(0)

    def save_current_preset(self) -> None:
        """Ask for a name and save the current settings as a preset."""
        name, ok = QInputDialog.getText(self, tr("Salvar predefinição"), tr("Nome da predefinição:"))
        name = name.strip()
        if not ok or not name:
            return
        s = self.get_settings()
        desc = f"{s.container.upper()} · {s.video_codec} · {s.audio_codec}"
        presets = [p for p in self.user_presets() if p.name != name] + [UserPreset(name, desc, s)]
        self._store_user_presets(presets)

    def delete_preset(self) -> None:
        """Ask which saved preset to delete."""
        mine = self.user_presets()
        if not mine:
            QMessageBox.information(self, tr("Predefinições"), tr("Nenhuma predefinição salva."))
            return
        name, ok = QInputDialog.getItem(self, tr("Excluir predefinição"), tr("Predefinição:"), [p.name for p in mine], 0, False)
        if ok:
            self._store_user_presets([p for p in mine if p.name != name])

    def export_xml(self) -> None:
        """Export the saved presets (or the current settings) to an XML file."""
        presets = self.user_presets()
        if not presets:  # nothing saved yet: export the current settings
            name, ok = QInputDialog.getText(self, tr("Exportar predefinição"),
                                            tr("Nenhuma predefinição salva. Nome para a configuração atual:"))
            if not ok or not name.strip():
                return
            presets = [UserPreset(name.strip(), "", self.get_settings())]
        path, _ = QFileDialog.getSaveFileName(self, tr("Exportar predefinições"), "IrisTranscode-predefinicoes.xml",
                                              "XML (*.xml)")
        if not path:
            return
        try:
            export_presets(path, presets)
        except OSError as exc:
            QMessageBox.warning(self, tr("Exportar predefinições"), str(exc))
            return
        QMessageBox.information(self, tr("Exportar predefinições"), tr("{n} predefinição(ões) exportada(s).", n=len(presets)))

    def import_xml(self) -> None:
        """Import presets from an XML file (same names are replaced)."""
        path, _ = QFileDialog.getOpenFileName(self, tr("Importar predefinições"), "", "XML (*.xml)")
        if not path:
            return
        try:
            loaded = import_presets(path)
        except PresetFileError as exc:
            QMessageBox.warning(self, tr("Importar predefinições"),
                                tr("Arquivo de predefinições inválido.") + f"\n\n{exc}")
            return
        names = {p.name for p in loaded}
        self._store_user_presets([p for p in self.user_presets() if p.name not in names] + loaded)
        QMessageBox.information(self, tr("Importar predefinições"), tr("{n} predefinição(ões) importada(s).", n=len(loaded)))

    def _on_kind(self) -> None:
        self._update_visibility()
        self._emit()

    def _on_container(self) -> None:
        w = self.get_settings()
        self._busy += 1
        try:
            self._populate_container(w)
            self._populate_vcodec_dependents(w)
            self._populate_audio(w)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    def _on_vcodec(self) -> None:
        w = self.get_settings()
        self._busy += 1
        try:
            self._populate_vcodec_dependents(w)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    def _on_profile(self) -> None:
        w = self.get_settings()
        self._busy += 1
        try:
            self._populate_pixel(w)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    def _on_pixel(self) -> None:
        self._update_visibility()
        self._emit()

    def _on_rate(self) -> None:
        self._update_visibility()
        self._emit()

    def _on_resolution(self) -> None:
        self._update_bitrate_suggestion()
        self._update_visibility()
        self._emit()

    def _on_acodec(self) -> None:
        w = self.get_settings()
        self._busy += 1
        try:
            self._populate_audio(w)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    def _on_img_format(self) -> None:
        w = self.get_settings()
        self._busy += 1
        try:
            self._populate_image(w)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    def _on_img_res(self) -> None:
        self._emit()

    # ---------------------------------------------------------- populating -- #
    def _populate_container(self, w: ConvertSettings) -> None:
        c = CONTAINERS[w.container]
        fill_combo(self.extension, [(e, f".{e}") for e in c.extensions], w.extension or c.extensions[0])
        items: list[tuple[str, str]] = []
        if not c.audio_only:
            items.append(("copy", "Copiar (sem recodificar)"))
        items += [(k, VIDEO_CODECS[k].label) for k in c.video if k in VIDEO_CODECS]
        items.append(("none", "Sem vídeo (somente áudio)"))
        want = w.video_codec if self.findable(items, w.video_codec) else (c.video[0] if c.video else "none")
        if c.audio_only:
            want = "none"
        fill_combo(self.vcodec, items, want)
        self.vcodec.setEnabled(not c.audio_only)
        self._mark_availability()

    @staticmethod
    def findable(items: list[tuple[str, str]], key: str) -> bool:
        return any(k == key for k, _ in items)

    def _populate_vcodec_dependents(self, w: ConvertSettings) -> None:
        key = self.vcodec.currentData()
        codec = VIDEO_CODECS.get(key)
        # profiles
        if codec and codec.profiles:
            fill_combo(self.profile, [(o.value, o.label) for o in codec.profiles],
                       w.video_profile if find_option(codec.profiles, w.video_profile) else codec.default_profile)
        else:
            fill_combo(self.profile, [("", "—")])
        # rate modes
        modes = codec.rate_modes if codec else ()
        fill_combo(self.rate, [(m, RATE_MODES[m]) for m in modes] or [("", "—")], w.rate_mode if w.rate_mode in modes else None)
        # quality scale
        if codec and codec.quality:
            q = codec.quality
            self.quality.set_range(q.minimum, q.maximum)
            self.quality.set_value(w.quality if q.minimum <= w.quality <= q.maximum else q.default)
            self.quality_label.setText(tr(q.label) + (tr("  (menor = melhor)") if q.lower_is_better else tr("  (maior = melhor)")))
        fill_combo(self.speed, [(o.value, o.label) for o in SPEEDS], w.speed)
        self._populate_pixel(w)
        self._update_bitrate_suggestion(w)
        self._mark_availability()

    def _populate_pixel(self, w: ConvertSettings) -> None:
        codec = VIDEO_CODECS.get(self.vcodec.currentData())
        if not codec:
            return
        opt = find_option(codec.profiles, self.profile.currentData() or "") if codec.profiles else None
        chromas = (opt.chromas if opt and opt.chromas else None) or codec.chromas
        depths = (opt.depths if opt and opt.depths else None) or codec.depths
        fill_combo(self.chroma, [(c, CHROMAS[c]) for c in chromas], w.chroma if w.chroma in chromas else None)
        fill_combo(self.depth, [(d, DEPTH_LABELS[d]) for d in depths], w.bit_depth if w.bit_depth in depths else None)
        fill_combo(self.color_model, [("yuv", "YUV"), ("rgb", "RGB")], w.color_model)
        with QSignalBlocker(self.alpha):
            self.alpha.setChecked(w.alpha)
        allowed = scan_choices(codec, opt)
        reason = tr("Este perfil não permite esta varredura.") if codec.interlace else tr("{c} não suporta vídeo entrelaçado.", c=codec.label)
        for key, _label in SCANS:
            if key != "auto":
                set_item_enabled(self.scan, key, key in allowed, reason)
        select_data(self.scan, w.scan if w.scan in allowed else "auto")

    def _populate_audio(self, w: ConvertSettings) -> None:
        c = CONTAINERS[self.container.currentData()]
        items = [("copy", "Copiar (sem recodificar)")] + [(k, AUDIO_CODECS[k].label) for k in c.audio if k in AUDIO_CODECS]
        if not c.audio_only:
            items.append(("none", "Sem áudio"))
        fill_combo(self.acodec, items, w.audio_codec if self.findable(items, w.audio_codec) else (c.audio[0] if c.audio else "copy"))
        codec = AUDIO_CODECS.get(self.acodec.currentData())
        if codec and codec.bitrates:
            with QSignalBlocker(self.abitrate):
                self.abitrate.setValue(w.audio_bitrate_kbps or codec.default_bitrate)
        self._mark_availability()

    def _populate_image(self, w: ConvertSettings) -> None:
        fmt = IMAGE_FORMATS[self.img_format.currentData()]
        if fmt.quality:
            q = fmt.quality
            self.img_quality.set_range(q.minimum, q.maximum)
            self.img_quality.set_value(w.image_quality if q.minimum <= w.image_quality <= q.maximum else q.default)
            self.img_quality_label.setText(tr(q.label))
        if fmt.compressions:
            fill_combo(self.img_comp, [(o.value, o.label) for o in fmt.compressions],
                       w.image_compression if find_option(fmt.compressions, w.image_compression) else None)
        fill_combo(self.img_depth, [(d, DEPTH_LABELS[d]) for d in fmt.depths], w.image_depth if w.image_depth in fmt.depths else None)
        with QSignalBlocker(self.img_alpha):
            self.img_alpha.setChecked(w.image_alpha and fmt.alpha)

    def _update_bitrate_suggestion(self, w: ConvertSettings | None = None) -> None:
        codec = VIDEO_CODECS.get(self.vcodec.currentData())
        if not codec:
            return
        key = self.resolution.currentData()
        height = next((h or (fx[1] if fx else None) for k, _l, h, fx in RESOLUTIONS if k == key), None) or 1080
        if key == "custom" and self.custom_h.value():
            height = self.custom_h.value()
        with QSignalBlocker(self.bitrate):
            if w is not None and w.bitrate_kbps > 0:
                self.bitrate.setValue(w.bitrate_kbps)
            elif self.bitrate_auto.isChecked():
                self.bitrate.setValue(suggest_bitrate_kbps(codec.key, height))

    def _mark_availability(self) -> None:
        caps = self.ctx.caps
        if caps is None:
            return
        for i in range(self.vcodec.count()):
            key = self.vcodec.itemData(i)
            codec = VIDEO_CODECS.get(key)
            if codec:
                ok = any(caps.has_encoder(e) for e in codec.encoders)
                set_item_enabled(self.vcodec, key, ok, "Codificador indisponível neste FFmpeg")
        for i in range(self.acodec.count()):
            key = self.acodec.itemData(i)
            codec = AUDIO_CODECS.get(key)
            if codec:
                ok = any(caps.has_encoder(e) for e in codec.encoders)
                set_item_enabled(self.acodec, key, ok, "Codificador indisponível neste FFmpeg")
        for i in range(self.img_format.count()):
            key = self.img_format.itemData(i)
            set_item_enabled(self.img_format, key, caps.has_encoder(IMAGE_FORMATS[key].encoder), "Codificador indisponível neste FFmpeg")

    def refresh_availability(self) -> None:
        """Grey out codecs this FFmpeg cannot encode."""
        self._mark_availability()
        self._update_visibility()
        self._update_preview()

    # ---------------------------------------------------------- visibility -- #
    def _update_visibility(self) -> None:
        kind = self.kind.value()
        media = kind == "media"
        self.tabs.setTabVisible(0, media)
        self.tabs.setTabVisible(1, media)
        self.tabs.setTabVisible(2, not media)
        if self.tabs.currentIndex() in (0, 1) and not media:
            self.tabs.setCurrentIndex(2)
        elif self.tabs.currentIndex() == 2 and media:
            self.tabs.setCurrentIndex(0)

        # --- video tab
        vkey = self.vcodec.currentData()
        codec = VIDEO_CODECS.get(vkey)
        c = CONTAINERS[self.container.currentData()]
        f = self.v_form
        self.extension.setVisible(self.extension.count() > 1)
        encoding = codec is not None
        f.setRowVisible(self.vcodec, True)
        f.setRowVisible(self.profile, bool(encoding and codec.profiles))
        for wdg in (self.resolution, self.custom_wrap, self.fps, self.scan):
            f.setRowVisible(wdg, encoding)
        res = self.resolution.currentData()
        fixed = next((fx for k, _l, _h, fx in RESOLUTIONS if k == res), None)
        f.setRowVisible(self.custom_wrap, encoding and (res == "custom" or fixed is not None))
        mode = self.rate.currentData() or ""
        f.setRowVisible(self.rate, bool(encoding and codec.rate_modes))
        f.setRowVisible(self.quality, bool(encoding and mode == "crf" and codec.quality))
        f.setRowVisible(self.bitrate_wrap, bool(encoding and mode in ("vbr", "cbr", "2pass")))
        self.bitrate.setEnabled(not self.bitrate_auto.isChecked())
        f.setRowVisible(self.speed, bool(encoding and codec.speed))
        f.setRowVisible(self.color_model, bool(encoding and codec.rgb and codec.key not in RGB_ONLY))
        f.setRowVisible(self.chroma, bool(encoding and (self.color_model.currentData() == "yuv" or not codec.rgb)))
        opt = find_option(codec.profiles, self.profile.currentData() or "") if encoding and codec.profiles else None
        alpha_ok = bool(encoding and codec.alpha and not (opt and opt.alpha is False))
        f.setRowVisible(self.alpha, alpha_ok)
        notes = []
        if encoding and codec.note:
            notes.append(tr(codec.note))
        if encoding and self.ctx.caps and not any(self.ctx.caps.has_encoder(e) for e in codec.encoders):
            notes.append(tr("⚠ Este FFmpeg não possui o codificador necessário."))
        self.note.setText(tr(" ").join(notes))
        f.setRowVisible(self.note, bool(notes))

        # --- audio tab
        a = self.a_form
        akey = self.acodec.currentData()
        acodec = AUDIO_CODECS.get(akey)
        a.setRowVisible(self.abitrate, bool(acodec and acodec.bitrates))
        a.setRowVisible(self.srate, acodec is not None)
        a.setRowVisible(self.channels, acodec is not None)
        a.setRowVisible(self.all_tracks, akey != "none")
        a_notes = []
        if acodec and acodec.note:
            a_notes.append(tr(acodec.note))
        if c.force_sample_rate:
            a_notes.append(tr("Este formato exige áudio PCM {k} kHz.", k=c.force_sample_rate // 1000))
        self.anote.setText(tr(" ").join(a_notes))
        a.setRowVisible(self.anote, bool(a_notes))

        # --- image tab
        i = self.i_form
        fmt = IMAGE_FORMATS[self.img_format.currentData()]
        i.setRowVisible(self.img_quality, fmt.quality is not None)
        i.setRowVisible(self.img_comp, bool(fmt.compressions))
        i.setRowVisible(self.img_depth, len(fmt.depths) > 1)
        i.setRowVisible(self.img_alpha, fmt.alpha)
        seq = kind == "sequence"
        i.setRowVisible(self.img_fps, seq)
        i.setRowVisible(self.img_start, seq)
        inote = ""
        if self.ctx.caps and not self.ctx.caps.has_encoder(fmt.encoder):
            inote = tr("⚠ Este FFmpeg não possui o codificador necessário.")
        self.inote.setText(inote)
        i.setRowVisible(self.inote, bool(inote))

    # ------------------------------------------------------------- settings -- #
    def get_settings(self) -> ConvertSettings:
        """Current panel state as :class:`ConvertSettings`."""
        kind = self.kind.value()
        s = ConvertSettings(output_kind=kind)
        s.container = self.container.currentData() or "mp4"
        s.extension = self.extension.currentData() or ""
        s.video_codec = self.vcodec.currentData() or "none"
        s.video_profile = self.profile.currentData() or ""
        s.resolution = (self.img_res if kind != "media" else self.resolution).currentData() or "source"
        s.custom_width, s.custom_height = self.custom_w.value(), self.custom_h.value()
        s.fit_mode = self.fit.currentData() or "fit"
        s.fps = self.fps.currentData() or "source"
        s.scan = self.scan.currentData() or "auto"
        s.rate_mode = self.rate.currentData() or "crf"
        s.quality = self.quality.value() if VIDEO_CODECS.get(s.video_codec) and VIDEO_CODECS[s.video_codec].quality else -1
        s.bitrate_kbps = 0 if self.bitrate_auto.isChecked() else self.bitrate.value()
        s.speed = self.speed.currentData() or "medium"
        s.color_model = self.color_model.currentData() or "yuv"
        s.chroma = self.chroma.currentData() or "420"
        s.bit_depth = self.depth.currentData() or 8
        s.alpha = self.alpha.isChecked() and self.alpha.isVisibleTo(self)
        s.color_space = self.cspace.currentData() or "auto"
        s.color_range = self.crange.currentData() or "auto"
        s.tonemap = self.tonemap.isChecked()
        s.tonemap_algorithm = self.tm_algo.currentData() or "hable"
        s.audio_codec = self.acodec.currentData() or "aac"
        acodec = AUDIO_CODECS.get(s.audio_codec)
        s.audio_bitrate_kbps = self.abitrate.value() if acodec and acodec.bitrates else 0
        s.sample_rate = self.srate.currentData() or "source"
        s.channels = self.channels.currentData() or "source"
        s.all_audio_tracks = self.all_tracks.isChecked()
        s.image_format = self.img_format.currentData() or "png"
        fmt = IMAGE_FORMATS[s.image_format]
        s.image_quality = self.img_quality.value() if fmt.quality else -1
        s.image_compression = self.img_comp.currentData() or "" if fmt.compressions else ""
        s.image_depth = self.img_depth.currentData() or 8
        s.image_alpha = self.img_alpha.isChecked()
        s.image_fps = self.img_fps.currentData() or "source"
        s.image_start_number = self.img_start.value()
        return s

    def set_settings(self, s: ConvertSettings) -> None:
        """Show the given settings in the panel."""
        self._busy += 1
        try:
            self.kind.set_value(s.output_kind)
            select_data(self.container, s.container if s.container in CONTAINERS else "mp4")
            self._populate_container(s)
            self._populate_vcodec_dependents(s)
            self._populate_audio(s)
            select_data(self.resolution, s.resolution)
            select_data(self.img_res, s.resolution)
            self.custom_w.setValue(s.custom_width)
            self.custom_h.setValue(s.custom_height)
            select_data(self.fit, s.fit_mode)
            select_data(self.fps, s.fps)
            select_data(self.scan, s.scan)
            with QSignalBlocker(self.bitrate_auto):
                self.bitrate_auto.setChecked(s.bitrate_kbps <= 0)
            if s.bitrate_kbps > 0:
                self.bitrate.setValue(s.bitrate_kbps)
            else:
                self._update_bitrate_suggestion()
            select_data(self.cspace, s.color_space)
            select_data(self.crange, s.color_range)
            with QSignalBlocker(self.tonemap):
                self.tonemap.setChecked(s.tonemap)
            select_data(self.tm_algo, s.tonemap_algorithm)
            select_data(self.srate, s.sample_rate)
            select_data(self.channels, s.channels)
            with QSignalBlocker(self.all_tracks):
                self.all_tracks.setChecked(s.all_audio_tracks)
            select_data(self.img_format, s.image_format)
            self._populate_image(s)
            select_data(self.img_fps, s.image_fps)
            self.img_start.setValue(s.image_start_number)
        finally:
            self._busy -= 1
        self._update_visibility()
        self._emit()

    # -------------------------------------------------------------- preview -- #
    def _update_preview(self) -> None:
        """Show blocking errors (red) or FFmpeg warnings for the current settings under the tabs."""
        s = self.get_settings()
        errors = validate(s)
        text = "\n".join(errors)
        if not errors:
            try:
                res = build_convert(Path("entrada.mp4"), Path("saida"), s, None, self.ctx.caps, "ffmpeg",
                                    render=self.ctx.render_policy())
                text = "\n".join("⚠ " + w for w in res.warnings)
            except BuildError as exc:
                text = str(exc)
        self.issues.setText(text)
        self.issues.setVisible(bool(text))

    def validation_errors(self) -> list[str]:
        """Blocking problems with the current settings (empty if OK)."""
        return validate(self.get_settings())

    def output_extension(self) -> str:
        """Extension the current settings will produce."""
        return output_extension(self.get_settings())

