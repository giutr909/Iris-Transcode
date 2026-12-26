"""Settings page: folders, language, theme, closing behaviour, download options (cookies/proxy/limits)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.downloader import BROWSERS
from ..core.errorlog import LOG_NAME
from ..core.hwaccel import CODEC_LABELS, RENDER_MODES
from ..core.paths import default_output_dir
from ..core.sniffer import SNIFF_BROWSERS
from ..i18n import LANGUAGES, language, tr
from .common import FolderPicker, card, fill_combo, label, set_item_enabled
from .context import AppContext
from .update_dialog import UpdateDialog

RENDER_HINTS = {
    "auto": "Usa a GPU quando ela gera exatamente o formato pedido (H.264, HEVC ou AV1 em 4:2:0) e a CPU nos demais "
            "casos e nas velocidades “Lento” e “Muito lento”. Se a GPU falhar, a tarefa é refeita na CPU.",
    "gpu": "Usa a GPU sempre que possível, em qualquer velocidade. O que a GPU não codifica (4:2:2, 4:4:4, alfa, sem "
           "perdas, 2 passagens, entrelaçado, ProRes, DNxHR…) continua na CPU, com aviso.",
    "cpu": "Tudo é codificado no processador: máxima compatibilidade e compressão, porém mais lento.",
}

CLOSE_ACTIONS = (("ask", "Perguntar"), ("tray", "Minimizar para a bandeja (continuar em segundo plano)"),
                 ("quit", "Sair do aplicativo"))


class SettingsPage(QWidget):
    """Settings page: folders, language, theme, simultaneous tasks, closing behaviour, download and error log."""
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.addWidget(label("Configurações", "title"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        body = QVBoxLayout(holder)
        body.setSpacing(14)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        cfg = ctx.config

        # General
        c2 = card(QVBoxLayout())
        l2 = c2.layout()
        l2.setContentsMargins(16, 14, 16, 14)
        l2.addWidget(label("GERAL", "section"))
        f2 = QFormLayout()
        f2.setHorizontalSpacing(16)
        self.out = FolderPicker(cfg.output_dir)
        reset = QPushButton(tr("Downloads"))
        reset.setToolTip(tr("Usar a pasta Downloads do usuário"))
        reset.clicked.connect(lambda: self.out.set_path(str(default_output_dir())))
        self.out.layout().addWidget(reset)
        self.language = QComboBox()
        fill_combo(self.language, LANGUAGES, cfg.language or language())
        self.theme = QComboBox()
        fill_combo(self.theme, [("light", "Claro"), ("dark", "Escuro")], cfg.theme)
        theme_reset = QPushButton(tr("Restaurar padrão"))
        theme_reset.setToolTip(tr("Voltar à aparência padrão (modo claro)"))
        theme_reset.clicked.connect(lambda: ctx.set_theme("light"))
        theme_row = QWidget()
        trl = QHBoxLayout(theme_row)
        trl.setContentsMargins(0, 0, 0, 0)
        trl.addWidget(self.theme, 1)
        trl.addWidget(theme_reset)
        ctx.themeChanged.connect(self._sync_theme)
        self.max_jobs = QSpinBox()
        self.max_jobs.setRange(0, 64)
        self.max_jobs.setSpecialValueText(tr("Sem limite"))
        self.max_jobs.setToolTip(tr("Quantos downloads/conversões rodam ao mesmo tempo. 0 = sem limite."))
        self.max_jobs.setValue(max(0, cfg.max_jobs))
        self.close_action = QComboBox()
        fill_combo(self.close_action, CLOSE_ACTIONS, cfg.close_action if cfg.close_action in ("ask", "tray", "quit") else "ask")
        f2.addRow(tr("Pasta de saída padrão"), self.out)
        f2.addRow(tr("Idioma"), self.language)
        f2.addRow(tr("Tema"), theme_row)
        f2.addRow(tr("Tarefas simultâneas"), self.max_jobs)
        f2.addRow(tr("Ao fechar a janela"), self.close_action)
        l2.addLayout(f2)
        body.addWidget(c2)

        # Render (GPU / CPU)
        c5 = card(QVBoxLayout())
        l5 = c5.layout()
        l5.setContentsMargins(16, 14, 16, 14)
        l5.addWidget(label("RENDERIZAÇÃO", "section"))
        f5 = QFormLayout()
        f5.setHorizontalSpacing(16)
        self.render_mode = QComboBox()
        fill_combo(self.render_mode, RENDER_MODES, cfg.render_mode if cfg.render_mode in ("auto", "gpu", "cpu") else "auto")
        self.render_mode.currentIndexChanged.connect(self._sync_render)
        self.render_gpu = QComboBox()
        self.render_gpu.setToolTip(tr("Qual codificador de GPU usar quando houver mais de um (ex.: placa integrada e dedicada)"))
        self.redetect = QPushButton(tr("Detectar novamente"))
        self.redetect.setToolTip(tr("Testa de novo os codificadores de GPU (use após instalar ou atualizar o driver de vídeo)"))
        self.redetect.clicked.connect(ctx.redetect_gpu)
        gpu_row = QWidget()
        grl = QHBoxLayout(gpu_row)
        grl.setContentsMargins(0, 0, 0, 0)
        grl.addWidget(self.render_gpu, 1)
        grl.addWidget(self.redetect)
        f5.addRow(tr("Codificar vídeo com"), self.render_mode)
        f5.addRow(tr("Codificador de GPU"), gpu_row)
        l5.addLayout(f5)
        self.gpu_status = label("", "muted", wrap=True)
        self.render_hint = label("", "muted", wrap=True)
        l5.addWidget(self.gpu_status)
        l5.addWidget(self.render_hint)
        body.addWidget(c5)
        ctx.gpuReady.connect(self._refresh_gpu)
        self._refresh_gpu()

        # Download
        c3 = card(QVBoxLayout())
        l3 = c3.layout()
        l3.setContentsMargins(16, 14, 16, 14)
        l3.addWidget(label("DOWNLOAD", "section"))
        f3 = QFormLayout()
        f3.setHorizontalSpacing(16)
        self.cookies_browser = QComboBox()
        fill_combo(self.cookies_browser, [(b, b.capitalize() if b else "Nenhum") for b in BROWSERS], cfg.cookies_browser)
        self.cookies_file = QLineEdit(cfg.cookies_file)
        self.cookies_file.setPlaceholderText(tr("cookies.txt (formato Netscape) — opcional"))
        self.proxy = QLineEdit(cfg.proxy)
        self.proxy.setPlaceholderText(tr("http://host:porta  ou  socks5://host:porta"))
        self.rate = QLineEdit(cfg.rate_limit)
        self.rate.setPlaceholderText(tr("ex.: 2M  (sem limite se vazio)"))
        self.frags = QSpinBox()
        self.frags.setRange(1, 16)
        self.frags.setValue(cfg.concurrent_fragments)
        self.sniff_browser = QComboBox()
        names = {k for k, _ in SNIFF_BROWSERS}
        fill_combo(self.sniff_browser, [(k, tr(v)) for k, v in SNIFF_BROWSERS],
                   cfg.sniffer_browser if cfg.sniffer_browser in names else "auto")
        f3.addRow(tr("Cookies do navegador"), self.cookies_browser)
        f3.addRow(tr("Arquivo de cookies"), self.cookies_file)
        f3.addRow(tr("Proxy"), self.proxy)
        f3.addRow(tr("Limite de velocidade"), self.rate)
        f3.addRow(tr("Fragmentos paralelos (HLS/DASH)"), self.frags)
        f3.addRow(tr("Navegador do “Buscar no navegador”"), self.sniff_browser)
        l3.addLayout(f3)
        self.playlist_folder = QCheckBox(tr("Criar uma pasta com o nome da playlist ao baixar playlists"))
        self.playlist_folder.setToolTip(tr("Cada playlist baixada vai para uma pasta nova, dentro da pasta de saída, "
                                           "com o nome da playlist."))
        self.playlist_folder.setChecked(cfg.playlist_folder)
        l3.addWidget(self.playlist_folder)
        l3.addWidget(label("Cookies permitem baixar conteúdo que exige login (sua conta). No Chrome/Edge recentes, prefira Firefox ou um cookies.txt.", "muted", wrap=True))
        body.addWidget(c3)

        # Error log
        c4 = card(QVBoxLayout())
        l4 = c4.layout()
        l4.setContentsMargins(16, 14, 16, 14)
        l4.addWidget(label("LOG DE ERROS", "section"))
        self.log_enabled = QCheckBox(tr("Salvar log de erros em TXT"))
        self.log_enabled.setChecked(cfg.error_log_enabled)
        self.log_enabled.setToolTip(tr("Cada erro grava título, link, minutagem, data/hora de início e do erro, "
                                       "código do erro e possível causa."))
        l4.addWidget(self.log_enabled)
        f4 = QFormLayout()
        f4.setHorizontalSpacing(16)
        self.log_dir = FolderPicker(cfg.error_log_dir or str(cfg.error_log_folder))
        open_log = QPushButton(tr("Abrir log"))
        open_log.clicked.connect(self._open_log)
        self.log_dir.layout().addWidget(open_log)
        f4.addRow(tr("Pasta do log"), self.log_dir)
        l4.addLayout(f4)
        l4.addWidget(label(tr("Arquivo: {f}", f=LOG_NAME), "muted"))
        self.log_enabled.toggled.connect(self.log_dir.setEnabled)
        self.log_dir.setEnabled(cfg.error_log_enabled)
        body.addWidget(c4)

        # Updates
        c6 = card(QVBoxLayout())
        l6 = c6.layout()
        l6.setContentsMargins(16, 14, 16, 14)
        l6.addWidget(label("ATUALIZAÇÕES", "section"))
        self.check_updates_cb = QCheckBox(tr("Verificar atualizações automaticamente ao abrir"))
        self.check_updates_cb.setChecked(cfg.check_updates)
        l6.addWidget(self.check_updates_cb)
        urow = QHBoxLayout()
        self.check_now_btn = QPushButton(tr("Verificar agora"))
        self.check_now_btn.clicked.connect(self._check_updates_now)
        urow.addWidget(self.check_now_btn)
        self.view_update_btn = QPushButton(tr("Ver atualização"))
        self.view_update_btn.setObjectName("primary")
        self.view_update_btn.setVisible(ctx.latest_update is not None)
        self.view_update_btn.clicked.connect(self._open_update_dialog)
        urow.addWidget(self.view_update_btn)
        urow.addStretch(1)
        l6.addLayout(urow)
        self.update_status = label(
            tr("Nova versão disponível: {v}", v=ctx.latest_update.version) if ctx.latest_update else "",
            "muted",
            wrap=True,
        )
        l6.addWidget(self.update_status)
        body.addWidget(c6)
        ctx.updateCheckFinished.connect(self.on_update_check_finished)

        about = label(tr("Iris Transcode {v} · código aberto (MIT) · FFmpeg e yt-dlp incluídos", v=__version__), "muted")
        about.setAlignment(Qt.AlignmentFlag.AlignRight)
        body.addWidget(about)
        body.addStretch(1)

        save = QPushButton(tr("Salvar"))
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        orow = QHBoxLayout()
        orow.addStretch(1)
        orow.addWidget(save)
        outer.addLayout(orow)

    def _refresh_gpu(self) -> None:
        """Fill the GPU choices with what really works on this computer (called again when detection ends)."""
        ctx = self.ctx
        probe = ctx.gpu
        families = probe.families() if probe else []
        keep = self.render_gpu.currentData() if self.render_gpu.count() else (ctx.config.render_gpu or "auto")
        items = [("auto", "Melhor disponível")]
        items += [(f.key, f"{f.label} — " + ", ".join(CODEC_LABELS[c] for c in probe.codecs_of(f))) for f in families]
        fill_combo(self.render_gpu, items, keep)
        set_item_enabled(self.render_mode, "gpu", bool(families), "Nenhum codificador de GPU funcional foi detectado")
        detecting = ctx.gpu_detecting or (probe is None and ctx.ffmpeg is not None)
        self.redetect.setEnabled(not detecting and ctx.caps is not None)
        if not ctx.ffmpeg:
            text = tr("FFmpeg não encontrado: não é possível detectar a GPU.")
        elif detecting:
            text = tr("Detectando os codificadores de GPU deste computador…")
        else:
            board = tr("Placa de vídeo: {g}", g=", ".join(probe.gpus) if probe and probe.gpus else tr("não identificada"))
            if families:
                text = board + "\n" + tr("Codificadores de GPU funcionando: {e}", e=probe.summary())
            else:
                text = board + "\n" + tr("Nenhum codificador de GPU funcionou neste computador; o vídeo será codificado na CPU.")
        self.gpu_status.setText(text)
        self._sync_render()

    def _sync_render(self) -> None:
        mode = self.render_mode.currentData() or "auto"
        probe = self.ctx.gpu
        self.render_gpu.setEnabled(mode != "cpu" and bool(probe and probe.families()))
        self.render_hint.setText(tr(RENDER_HINTS.get(mode, "")))

    def _sync_theme(self, theme: str) -> None:
        """Keep the combo in step with the sidebar switch / “Restaurar padrão”."""
        i = self.theme.findData(theme)
        if i >= 0:
            self.theme.setCurrentIndex(i)

    def _open_log(self) -> None:
        path = Path(self.log_dir.path() or self.ctx.config.error_log_folder) / LOG_NAME
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(self, tr("Log de erros"), tr("Nenhum erro registrado ainda em:\n{p}", p=path))

    def _check_updates_now(self) -> None:
        self.check_now_btn.setEnabled(False)
        self.update_status.setText(tr("Verificando atualizações…"))
        self.ctx.check_updates(manual=True)

    def on_update_check_finished(self, info, message: str) -> None:  # noqa: ANN001
        self.check_now_btn.setEnabled(True)
        self.view_update_btn.setVisible(info is not None or self.ctx.latest_update is not None)
        if message:
            self.update_status.setText(message)

    def _open_update_dialog(self) -> None:
        if self.ctx.latest_update is not None:
            UpdateDialog(self.ctx, self.ctx.latest_update, self).exec()

    def _save(self) -> None:
        cfg = self.ctx.config
        cfg.output_dir = self.out.path() or cfg.output_dir
        cfg.max_jobs = self.max_jobs.value()
        cfg.error_log_enabled = self.log_enabled.isChecked()
        cfg.error_log_dir = self.log_dir.path()
        cfg.close_action = self.close_action.currentData() or "ask"
        cfg.cookies_browser = self.cookies_browser.currentData() or ""
        cfg.cookies_file = self.cookies_file.text().strip()
        cfg.proxy = self.proxy.text().strip()
        cfg.rate_limit = self.rate.text().strip()
        cfg.concurrent_fragments = self.frags.value()
        cfg.playlist_folder = self.playlist_folder.isChecked()
        cfg.sniffer_browser = self.sniff_browser.currentData()
        cfg.render_mode = self.render_mode.currentData() or "auto"
        cfg.check_updates = self.check_updates_cb.isChecked()
        if self.ctx.gpu is not None:  # still detecting: the list is incomplete, keep the saved choice
            cfg.render_gpu = self.render_gpu.currentData() or "auto"
        new_lang = self.language.currentData()
        lang_changed = new_lang != language()
        cfg.language = new_lang
        self.ctx.save()
        if self.theme.currentData() != cfg.theme:
            self.ctx.set_theme(self.theme.currentData())
        if lang_changed:
            self.ctx.languageChanged.emit(new_lang)
