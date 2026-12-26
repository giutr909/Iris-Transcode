"""Download page: paste a URL, pick video quality or audio-only format, optionally convert afterwards."""

from __future__ import annotations

import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.converter import convert_file
from ..core.downloader import (
    AUDIO_CHANNELS,
    AUDIO_DEFAULT_QUALITY,
    AUDIO_FORMATS,
    IMAGE_EXTS,
    MERGE_CONTAINERS,
    QUALITIES,
    DownloadFailure,
    DownloadOptions,
    audio_quality_items,
    audio_rate_items,
    download,
    download_summary,
    fetch_info,
    human_bytes,
)
from ..core.ffmpeg import format_duration
from ..core.jobs import Job
from ..core.settings import ConvertSettings
from ..core.sniffer import SniffedMedia, playwright_available
from ..i18n import tr
from .common import FolderPicker, Segmented, card, fill_combo, label
from .context import AppContext
from .sniffer_dialog import SnifferDialog

SLOW_ANALYSIS_SECS = 8  # after this, suggest downloading straight away
_MEDIA_ROLE = Qt.ItemDataRole.UserRole


class DownloadPage(QWidget):
    """Download page: paste a link, optionally analyse it, choose video quality or audio-only format."""
    analyzed = Signal(int, object, str)  # request id, info dict | None, error
    thumbLoaded = Signal(bytes)
    mediaThumbLoaded = Signal(int, int, bytes)  # analysis id, row of the media list, image data

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.info: dict | None = None
        self._analysis_id = 0
        self._analysis_t0 = 0.0
        self._analysis_timer = QTimer(self)
        self._analysis_timer.setInterval(500)
        self._analysis_timer.timeout.connect(self._tick_analysis)
        self.on_submitted: Callable[[], None] = lambda: None
        self.convert_settings: Callable[[], ConvertSettings] = ConvertSettings
        self._thumb_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="iris-thumb")
        self._sniffer: SnifferDialog | None = None
        prefs = ctx.config.download_prefs or {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(12)
        outer.addWidget(label("Baixar", "title"))
        outer.addWidget(label("Cole a URL.", "subtitle"))

        # URL row
        row = QHBoxLayout()
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://…")
        self.url.returnPressed.connect(self._analyze)
        self.url.textEdited.connect(self._url_edited)
        paste = QPushButton(tr("Colar"))
        paste.clicked.connect(self._paste)
        self.analyze_btn = QPushButton(tr("Analisar"))
        self.analyze_btn.setToolTip(tr("Opcional: lê título, duração e formatos. Você pode clicar em “Baixar” direto, sem analisar."))
        self.analyze_btn.clicked.connect(self._analyze_or_cancel)
        row.addWidget(self.url, 1)
        row.addWidget(paste)
        row.addWidget(self.analyze_btn)
        outer.addLayout(row)

        self.status = label("", "muted", wrap=True, fade=True)
        outer.addWidget(self.status)
        sniff_row = QHBoxLayout()
        self.sniff_btn = QPushButton(tr("Buscar no navegador (player protegido / dinâmico)…"))
        self.sniff_btn.setToolTip(
            tr("Abre a página em um navegador real e captura os fluxos de vídeo (HLS, DASH, MP4) que o player carrega.")
        )
        self.sniff_btn.clicked.connect(self._open_sniffer)
        sniff_row.addWidget(self.sniff_btn)
        sniff_row.addStretch(1)
        outer.addLayout(sniff_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        body = QVBoxLayout(holder)
        body.setContentsMargins(0, 0, 6, 0)
        body.setSpacing(12)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)

        # info card
        self.info_card = card(QHBoxLayout())
        il = self.info_card.layout()
        il.setContentsMargins(14, 14, 14, 14)
        self.thumb = QLabel()
        self.thumb.setFixedSize(176, 99)  # 16:9, compact preview
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("border-radius: 8px; background: #000;")
        il.addWidget(self.thumb)
        meta = QVBoxLayout()
        self.title_lb = label("", wrap=True)
        self.title_lb.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.meta_lb = label("", "muted", wrap=True)
        self.warn_lb = label("", "warn", wrap=True, fade=True)
        meta.addWidget(self.title_lb)
        meta.addWidget(self.meta_lb)
        meta.addWidget(self.warn_lb)
        meta.addStretch(1)
        il.addLayout(meta, 1)
        body.addWidget(self.info_card)
        self.info_card.hide()

        # media of a post (carousel / images): download all of them or only the ones ticked
        self.media_card = card(QVBoxLayout())
        ml = self.media_card.layout()
        ml.setContentsMargins(16, 12, 16, 12)
        ml.setSpacing(8)
        mhead = QHBoxLayout()
        self.media_lb = label("", wrap=True)
        self.media_lb.setStyleSheet("font-weight: 600;")
        all_btn = QPushButton(tr("Todas"))
        all_btn.clicked.connect(lambda: self._check_media(True))
        none_btn = QPushButton(tr("Nenhuma"))
        none_btn.clicked.connect(lambda: self._check_media(False))
        mhead.addWidget(self.media_lb, 1)
        mhead.addWidget(all_btn)
        mhead.addWidget(none_btn)
        ml.addLayout(mhead)
        self.media_list = QListWidget()
        self.media_list.setIconSize(QSize(96, 64))
        self.media_list.setMinimumHeight(150)
        self.media_list.setMaximumHeight(260)
        self.media_list.itemChanged.connect(lambda _it: self._update_media_label())
        ml.addWidget(self.media_list)
        ml.addWidget(label("Marque as mídias que deseja baixar. Imagens são salvas no formato e resolução originais.",
                           "muted", wrap=True))
        body.addWidget(self.media_card)
        self.media_card.hide()

        # options
        opt = card(QVBoxLayout())
        ol = opt.layout()
        ol.setContentsMargins(16, 14, 16, 14)
        ol.setSpacing(12)
        self.mode = Segmented([("video", "Vídeo"), ("audio", "Apenas áudio")])
        self.mode.changed.connect(lambda _k: self._sync())
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode)
        mode_row.addStretch(1)
        ol.addLayout(mode_row)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        # video
        self.quality = QComboBox()
        fill_combo(self.quality, QUALITIES)
        self.container = QComboBox()
        fill_combo(self.container, MERGE_CONTAINERS)
        # audio only
        self.audio_fmt = QComboBox()
        fill_combo(self.audio_fmt, AUDIO_FORMATS, prefs.get("audio_format", "mp3"))
        self.audio_fmt.currentIndexChanged.connect(self._on_audio_format)
        self.audio_q = QComboBox()
        self.audio_rate = QComboBox()
        self.audio_ch = QComboBox()
        fill_combo(self.audio_ch, AUDIO_CHANNELS, prefs.get("audio_channels", "source"))
        self.format_id = QComboBox()
        self.format_id.addItem(tr("Automático (seguir qualidade)"), "")

        form.addRow(tr("Qualidade"), self.quality)
        form.addRow(tr("Contêiner"), self.container)
        form.addRow(tr("Formato de áudio"), self.audio_fmt)
        form.addRow(tr("Qualidade / taxa de bits"), self.audio_q)
        form.addRow(tr("Taxa de amostragem"), self.audio_rate)
        form.addRow(tr("Canais"), self.audio_ch)
        form.addRow(tr("Formato específico"), self.format_id)
        self.form = form
        ol.addLayout(form)

        checks = QGridLayout()
        checks.setHorizontalSpacing(18)
        self.subs = QCheckBox(tr("Legendas"))
        self.sub_langs = QLineEdit("pt.*,en.*")
        self.sub_langs.setFixedWidth(120)
        self.embed_subs = QCheckBox(tr("Embutir"))
        self.thumb_cb = QCheckBox(tr("Miniatura"))
        self.meta_cb = QCheckBox(tr("Metadados"))
        self.meta_cb.setChecked(True)
        self.playlist = QCheckBox(tr("Baixar playlist inteira"))
        self.hls_ffmpeg = QCheckBox(tr("HLS via FFmpeg"))
        self.hls_ffmpeg.setToolTip(tr("Use se o downloader nativo de HLS falhar em algum stream."))
        sub_row = QHBoxLayout()
        for w in (self.subs, self.sub_langs, self.embed_subs):
            sub_row.addWidget(w)
        sub_row.addStretch(1)
        checks.addLayout(sub_row, 0, 0, 1, 3)
        for i, w in enumerate((self.thumb_cb, self.meta_cb, self.playlist, self.hls_ffmpeg)):
            checks.addWidget(w, 1, i)
        checks.setColumnStretch(4, 1)
        ol.addLayout(checks)
        self.playlist.hide()
        self.subs.toggled.connect(lambda c: (self.sub_langs.setEnabled(c), self.embed_subs.setEnabled(c)))
        self.sub_langs.setEnabled(False)
        self.embed_subs.setEnabled(False)
        body.addWidget(opt)

        # post convert
        post = card(QVBoxLayout())
        pl = post.layout()
        pl.setContentsMargins(16, 12, 16, 12)
        self.post_convert = QCheckBox(tr("Converter depois de baixar, usando as configurações da aba Converter"))
        pl.addWidget(self.post_convert)
        self.post_hint = label("", "muted", wrap=True)
        pl.addWidget(self.post_hint)
        self.post_convert.toggled.connect(self._update_post_hint)
        body.addWidget(post)
        body.addStretch(1)

        # bottom
        bottom = card(QHBoxLayout())
        bl = bottom.layout()
        bl.setContentsMargins(14, 10, 14, 10)
        bl.addWidget(QLabel(tr("Salvar em:")))
        self.out = FolderPicker(ctx.config.output_dir)
        bl.addWidget(self.out, 1)
        self.go = QPushButton(tr("Baixar"))
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._start)
        bl.addWidget(self.go)
        outer.addWidget(bottom)

        self.analyzed.connect(self._on_analyzed)
        self.thumbLoaded.connect(self._on_thumb)
        self.mediaThumbLoaded.connect(self._on_media_thumb)
        self.mode.set_value(prefs.get("mode", "video"))
        self._on_audio_format(prefs.get("audio_quality", ""), prefs.get("audio_rate", "source"))

    # --------------------------------------------------------------- helpers -- #
    @property
    def audio_mode(self) -> bool:
        """True when “Audio only” is selected."""
        return self.mode.value() == "audio"

    def _paste(self) -> None:
        self.url.setText(QGuiApplication.clipboard().text().strip())
        self._url_edited()

    def _on_audio_format(self, want_quality: object = None, want_rate: object = None) -> None:
        fmt = self.audio_fmt.currentData() or "mp3"
        keep_q = want_quality if isinstance(want_quality, str) and want_quality else None
        keep_r = want_rate if isinstance(want_rate, str) and want_rate else self.audio_rate.currentData()
        items = audio_quality_items(fmt)
        fill_combo(self.audio_q, items or [("", "—")], keep_q or AUDIO_DEFAULT_QUALITY.get(fmt))
        fill_combo(self.audio_rate, audio_rate_items(fmt), keep_r or "source")
        self._sync()

    def _sync(self) -> None:
        audio = self.audio_mode
        original = self.audio_fmt.currentData() == "best"
        f = self.form
        f.setRowVisible(self.quality, not audio)
        f.setRowVisible(self.container, not audio)
        f.setRowVisible(self.audio_fmt, audio)
        f.setRowVisible(self.audio_q, audio and not original)
        f.setRowVisible(self.audio_rate, audio and not original)
        f.setRowVisible(self.audio_ch, audio and not original)
        self.embed_subs.setVisible(not audio)
        self._fill_formats()

    def _fill_formats(self) -> None:
        keep = self.format_id.currentData()
        self.format_id.clear()
        self.format_id.addItem(tr("Automático (seguir qualidade)"), "")
        formats = (self.info or {}).get("formats") or []
        audio = self.audio_mode
        for f in sorted(formats, key=lambda f: (f["height"] or 0, f["tbr"] or 0), reverse=True):
            is_audio = f["vcodec"] in (None, "none") and f["acodec"] not in (None, "none")
            if audio and not is_audio:
                continue
            res = f"{f['height']}p" if f["height"] else tr("áudio")
            fps = f" {f['fps']:g}fps" if f["fps"] and f["fps"] > 30 else ""
            codec = (f["vcodec"] if f["vcodec"] not in (None, "none") else f["acodec"]) or ""
            tbr = f" {f['tbr']:.0f}k" if audio and f["tbr"] else ""
            size = human_bytes(f["size"])
            self.format_id.addItem(f"{f['id']} — {f['ext']} {res}{fps} {codec[:12]}{tbr} {size}".strip(), f["id"])
        idx = self.format_id.findData(keep)
        self.format_id.setCurrentIndex(max(idx, 0))
        self.form.setRowVisible(self.format_id, self.format_id.count() > 1)

    def _update_post_hint(self) -> None:
        if self.post_convert.isChecked():
            s = self.convert_settings()
            self.post_hint.setText(tr("Perfil atual: {c} · vídeo {v} · áudio {a}", c=s.container.upper(), v=s.video_codec,
                                      a=s.audio_codec))
        else:
            self.post_hint.setText("")

    def showEvent(self, e) -> None:  # noqa: N802, ANN001
        self._update_post_hint()
        super().showEvent(e)

    def set_url(self, url: str) -> None:
        """Put a link in the URL box."""
        self.url.setText(url)

    def _build_options(self, url: str) -> DownloadOptions:
        cfg = self.ctx.config
        audio = self.audio_mode
        return DownloadOptions(
            url=url, out_dir=Path(self.out.path() or cfg.output_dir),
            quality="audio" if audio else self.quality.currentData(), container=self.container.currentData(),
            audio_format=self.audio_fmt.currentData() or "mp3", audio_quality=self.audio_q.currentData() or "",
            audio_sample_rate=self.audio_rate.currentData() or "source", audio_channels=self.audio_ch.currentData() or "source",
            format_id=self.format_id.currentData() or "",
            subtitles=self.subs.isChecked(), sub_langs=self.sub_langs.text(), embed_subs=self.embed_subs.isChecked(),
            thumbnail=self.thumb_cb.isChecked(), metadata=self.meta_cb.isChecked(),
            playlist=self.playlist.isVisible() and self.playlist.isChecked(), playlist_folder=cfg.playlist_folder,
            cookies_browser=cfg.cookies_browser,
            cookies_file=cfg.cookies_file, proxy=cfg.proxy, rate_limit=cfg.rate_limit,
            concurrent_fragments=cfg.concurrent_fragments, prefer_ffmpeg_hls=self.hls_ffmpeg.isChecked(),
            is_playlist=self.playlist.isVisible() and self.playlist.isChecked(),
        )

    def _remember_prefs(self) -> None:
        self.ctx.config.download_prefs = {
            "mode": self.mode.value(), "audio_format": self.audio_fmt.currentData(),
            "audio_quality": self.audio_q.currentData() or "", "audio_rate": self.audio_rate.currentData() or "source",
            "audio_channels": self.audio_ch.currentData() or "source",
        }

    # --------------------------------------------------------------- analyze -- #
    @property
    def analyzing(self) -> bool:
        """True while an analysis is running."""
        return self._analysis_timer.isActive()

    def _analyze_or_cancel(self) -> None:
        if self.analyzing:
            self._finish_analysis()
            self.status.setStyleSheet("")
            self.status.setText(tr("Análise cancelada."))
        else:
            self._analyze()

    def _url_edited(self) -> None:
        # a new link invalidates the previous analysis (and its playlist choice)
        if self.analyzing:
            self._finish_analysis()
            self.status.setText("")
        if self.info is not None:
            self.info = None
            self.info_card.hide()
            self._show_media([])
            self.playlist.hide()
            self._fill_formats()

    def _analyze(self) -> None:
        url = self.url.text().strip()
        if not url or self.analyzing:
            return
        self._analysis_id += 1
        req = self._analysis_id
        self._analysis_t0 = time.monotonic()
        self._analysis_timer.start()
        self.analyze_btn.setText(tr("Cancelar análise"))
        self.status.setStyleSheet("")
        self.status.setToolTip("")
        self.status.setText(tr("Analisando…"))
        opts = self._build_options(url)
        opts.format_id = ""

        def work() -> None:
            try:
                self.analyzed.emit(req, fetch_info(opts, self.ctx.ffmpeg), "")
            except DownloadFailure as exc:
                self.analyzed.emit(req, None, str(exc))
            except Exception as exc:  # noqa: BLE001
                self.analyzed.emit(req, None, tr("Erro inesperado: {e}", e=exc))

        threading.Thread(target=work, daemon=True, name="iris-transcode-analyze").start()

    def _tick_analysis(self) -> None:
        secs = int(time.monotonic() - self._analysis_t0)
        text = tr("Analisando… {s}s", s=secs)
        if secs >= SLOW_ANALYSIS_SECS:
            text += "  " + tr("— está demorando: clique em “Baixar” para baixar sem análise.")
        self.status.setText(text)

    def _finish_analysis(self) -> None:
        self._analysis_id += 1  # results still in flight are ignored
        self._analysis_timer.stop()
        self.analyze_btn.setText(tr("Analisar"))

    def _on_analyzed(self, req: int, info: dict | None, error: str) -> None:
        if req != self._analysis_id:
            return  # cancelled or superseded
        secs = time.monotonic() - self._analysis_t0
        self._finish_analysis()
        if info is None:
            self.info = None
            self.info_card.hide()
            self._show_media([])
            msg = error or tr("falha desconhecida")
            if "Unable to extract" in msg and tr("Buscar no navegador") not in msg:
                msg += "\n" + tr("➜ Tente “Buscar no navegador” ou clique em “Baixar” sem analisar.")
            self.status.setStyleSheet("color: #ff6b6b;")
            self.status.setText(tr("Não foi possível analisar: {m}", m=msg))
            return
        self.info = info
        self.status.setStyleSheet("")
        self.status.setText(tr("Pronto para baixar (análise em {s:.1f}s).", s=secs))
        self.info_card.show()
        self.title_lb.setText(info["title"])
        bits = [b for b in (info["uploader"], format_duration(info["duration"]) if info["duration"] else "", info["extractor"]) if b]
        if info["is_playlist"]:
            bits.append(tr("playlist · {n} itens", n=info["count"]))
        media = info.get("media") or []
        if info.get("images_only"):
            bits.append(tr("somente imagens · {n}", n=len(media)))
        elif media:
            bits.append(tr("post com {n} mídias", n=len(media)))
        self.meta_lb.setText(" · ".join(bits))
        self.warn_lb.setText(tr("⚠ Conteúdo protegido por DRM — não pode ser baixado.") if info["drm"] else "")
        self.thumb.setPixmap(QPixmap())
        if info["thumbnail"]:
            self._thumb_pool.submit(self._load_thumb, info["thumbnail"])

        top = max(info["heights"], default=0)
        quals = [(k, lb) for k, lb in QUALITIES if k == "best" or not top or int(k) <= top]
        fill_combo(self.quality, quals, self.quality.currentData() or "best")
        if info["is_playlist"]:
            self.playlist.setText(tr("Baixar playlist inteira ({n} itens)", n=info["count"]))
        else:
            self.playlist.setText(tr("Baixar a playlist inteira em vez de só este vídeo"))
        if not self.playlist.isVisible():  # first analysis of this link: default = what the link points to
            self.playlist.setChecked(info["is_playlist"])
        self.playlist.setVisible(info["playlist_available"])
        self._show_media(media if len(media) > 1 else [])
        self._sync()

    # ------------------------------------------------------------ post media -- #
    def _show_media(self, media: list[dict]) -> None:
        """List the media of a post (one row each, ticked) — hidden for a single item / plain video."""
        self.media_list.blockSignals(True)
        self.media_list.clear()
        for row, m in enumerate(media):
            kind = tr("Imagem") if m["kind"] == "image" else tr("Vídeo")
            text = f"{m.get('index', row + 1)} · {kind}"
            if m["kind"] == "video" and m.get("duration"):
                text += f" · {format_duration(m['duration'])}"
            it = QListWidgetItem(text)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            it.setData(_MEDIA_ROLE, m)
            self.media_list.addItem(it)
            if m.get("thumb"):
                self._thumb_pool.submit(self._load_media_thumb, self._analysis_id, row, m["thumb"])
        self.media_list.blockSignals(False)
        self.media_card.setVisible(bool(media))
        self._update_media_label()

    def _check_media(self, on: bool) -> None:
        state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
        for i in range(self.media_list.count()):
            self.media_list.item(i).setCheckState(state)

    def _selected_media(self) -> list[dict]:
        return [self.media_list.item(i).data(_MEDIA_ROLE) for i in range(self.media_list.count())
                if self.media_list.item(i).checkState() == Qt.CheckState.Checked]

    def _update_media_label(self) -> None:
        n = self.media_list.count()
        self.media_lb.setText(tr("Mídias do post: {k} de {n} selecionada(s)", k=len(self._selected_media()), n=n))

    @staticmethod
    def _fetch_thumb_bytes(url: str, proxy: str = "", max_bytes: int = 10 * 1024 * 1024) -> bytes | None:
        from urllib.parse import urlparse

        if urlparse(url).scheme.lower() not in ("http", "https"):
            return None
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        handlers: list[urllib.request.BaseHandler] = []
        if proxy and proxy.startswith(("http://", "https://")):
            handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        opener = urllib.request.build_opener(*handlers)
        with opener.open(req, timeout=15) as resp:
            data = resp.read(max_bytes + 1)
            return None if len(data) > max_bytes else data

    def _load_media_thumb(self, req: int, row: int, url: str) -> None:
        try:
            data = self._fetch_thumb_bytes(url, self.ctx.config.proxy)
            if data:
                self.mediaThumbLoaded.emit(req, row, data)
        except Exception:  # noqa: BLE001
            pass

    def _on_media_thumb(self, req: int, row: int, data: bytes) -> None:
        if req != self._analysis_id or row >= self.media_list.count():
            return  # thumbnail of an earlier analysis
        pm = QPixmap()
        if pm.loadFromData(data):
            size = self.media_list.iconSize()
            self.media_list.item(row).setIcon(QIcon(pm.scaled(size, Qt.AspectRatioMode.KeepAspectRatio,
                                                              Qt.TransformationMode.SmoothTransformation)))

    def _load_thumb(self, url: str) -> None:
        try:
            data = self._fetch_thumb_bytes(url, self.ctx.config.proxy)
            if data:
                self.thumbLoaded.emit(data)
        except Exception:  # noqa: BLE001
            pass

    def _on_thumb(self, data: bytes) -> None:
        pm = QPixmap()
        if pm.loadFromData(data):
            self.thumb.setPixmap(pm.scaled(self.thumb.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                           Qt.TransformationMode.SmoothTransformation))

    # --------------------------------------------------------------- download -- #
    def _start(self) -> None:
        url = self.url.text().strip()
        if not url:
            QMessageBox.information(self, tr("Baixar"), tr("Cole um link primeiro."))
            return
        media = (self.info or {}).get("media") or []
        chosen = self._selected_media() if self.media_card.isVisible() else media
        if media and not chosen:
            QMessageBox.information(self, tr("Baixar"), tr("Selecione ao menos uma mídia do post."))
            return
        images_only = bool(chosen) and all(m["kind"] == "image" for m in chosen)
        if not self.ctx.ffmpeg and not images_only:
            QMessageBox.warning(self, "FFmpeg", tr("FFmpeg não encontrado — necessário para juntar vídeo e áudio. Veja Configurações."))
            return
        if self.analyzing:  # don't wait for a slow analysis: download straight away
            self._finish_analysis()
            self.status.setStyleSheet("")
            self.status.setText(tr("Baixando sem análise."))
        self.ctx.config.output_dir = self.out.path() or self.ctx.config.output_dir
        self._remember_prefs()
        self.ctx.save()
        title = self.info["title"] if self.info else url
        opts = self._build_options(url)
        if chosen:
            opts.media_items = list(chosen)
            opts.playlist = opts.is_playlist = False
        self.submit_download(opts, title)

    def submit_download(self, opts: DownloadOptions, title: str) -> None:
        """Queue a download (and the optional conversion afterwards)."""
        post = self.convert_settings() if self.post_convert.isChecked() else None
        if post:
            from ..core.builder import validate

            errors = validate(post)
            if errors:
                QMessageBox.warning(self, tr("Configuração de conversão inválida"), "\n".join(errors))
                return
        ctx = self.ctx

        def run(job: Job) -> Path:
            render = ctx.render_policy()  # read when the job starts: Settings may change while it waits
            paths = download(job, replace(opts, render=render), ctx.ffmpeg, (0.0, 0.7 if post else 1.0))
            if not paths:
                raise DownloadFailure(tr("Nenhum arquivo foi gerado."))
            media = [p for p in paths if p.suffix.lower().lstrip(".") not in IMAGE_EXTS]  # images are not converted
            if not post or not media:
                return paths[0]
            out = media[0]
            for i, p in enumerate(media):
                span = 0.3 / len(media)
                out = convert_file(job, p, opts.out_dir, post, ctx.ffmpeg, ctx.caps, (0.7 + i * span, 0.7 + (i + 1) * span),
                                   render=render)
            return out

        encoder = download_summary(opts)
        if post:
            from ..core.presets import settings_summary

            encoder += " → " + settings_summary(post)
        self.ctx.submit(Job("download", title, run, source=opts.url, encoder=encoder))
        self.on_submitted()

    # ---------------------------------------------------------------- sniffer -- #
    def _open_sniffer(self) -> None:
        if self._sniffer is not None and self._sniffer.isVisible():
            self._sniffer.raise_()
            self._sniffer.activateWindow()
            return
        url = self.url.text().strip()
        if not url:
            QMessageBox.information(self, tr("Buscar no navegador"), tr("Cole o endereço da página que contém o player."))
            return
        if not playwright_available():
            QMessageBox.warning(self, tr("Buscar no navegador"),
                                tr("O componente de navegador do Iris Transcode está ausente — reinstale o aplicativo."))
            return
        dlg = SnifferDialog(self, url, self.ctx.config.sniffer_browser)
        dlg.downloadRequested.connect(self._download_sniffed)
        dlg.finished.connect(lambda _r: setattr(self, "_sniffer", None))
        dlg.show()
        self._sniffer = dlg

    def _download_sniffed(self, m: SniffedMedia, cookies: Path | None) -> None:
        cfg = self.ctx.config
        opts = DownloadOptions(
            url=m.url, out_dir=Path(self.out.path() or cfg.output_dir), headers=dict(m.headers),
            cookies_file=str(cookies) if cookies else cfg.cookies_file,
            cookies_browser="" if cookies else cfg.cookies_browser,
            proxy=cfg.proxy, rate_limit=cfg.rate_limit,
            concurrent_fragments=cfg.concurrent_fragments, filename=m.page_title or "video",
            quality="audio" if self.audio_mode else (self.quality.currentData() or "best"),
            container=self.container.currentData() or "auto",
            prefer_ffmpeg_hls=self.hls_ffmpeg.isChecked(),
            metadata=self.meta_cb.isChecked(), playlist_folder=cfg.playlist_folder, direct=True,
        )
        if self.audio_mode:
            opts.audio_format = self.audio_fmt.currentData() or "mp3"
            opts.audio_quality = self.audio_q.currentData() or ""
            opts.audio_sample_rate = self.audio_rate.currentData() or "source"
            opts.audio_channels = self.audio_ch.currentData() or "source"
        self.submit_download(opts, m.page_title or m.url)
