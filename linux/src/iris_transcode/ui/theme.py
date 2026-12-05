"""Application stylesheet — the “Aurora” look (light and dark) — and the bundled fonts.

Colour rule 60-30-10: 60% background (base colour + soft light blobs painted by ``chrome.AuroraBackground``),
30% glass surfaces (sidebar, cards, fields, buttons), 10% accent (primary button, active page, selection, progress).
Fonts (SIL Open Font License, in ``assets/fonts``): Unbounded for the app name, Plus Jakarta Sans for everything else.
"""

from __future__ import annotations

from pathlib import Path

FONT = "Plus Jakarta Sans"   # every window, tab, box and menu
TITLE_FONT = "Unbounded"     # only the app name at the top of the sidebar
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
QUEUE_ROW_STEPS = 8          # queue row heights: 44, 62, 80 … px (progress bar margin per step)

PALETTES: dict[str, dict] = {
    "dark": {
        # "pastel graphite": the light palette's dark twin — same light blobs in the same places, desaturated,
        # over a neutral graphite base; soft violet accent
        "base": "#1b1b20",
        # background blobs: (x, y, radius relative to the longest side, RGBA)
        "blobs": [(0.08, 0.10, 0.75, (128, 118, 172, 95)),   # greyish lavender
                  (0.95, 0.05, 0.70, (168, 132, 154, 80)),   # greyish pink
                  (0.85, 0.95, 0.80, (112, 150, 145, 70)),   # greyish mint
                  (0.25, 1.00, 0.65, (118, 136, 172, 80))],  # greyish sky
        "glass": "rgba(255, 255, 255, 0.06)", "glass_side": "rgba(255, 255, 255, 0.04)",
        "glass_hi": "rgba(255, 255, 255, 0.10)",
        "edge": "rgba(255, 255, 255, 0.09)", "edge_top": "rgba(255, 255, 255, 0.14)",
        "btn": "rgba(255, 255, 255, 0.07)", "btn_h": "rgba(255, 255, 255, 0.12)",
        "input": "rgba(8, 8, 10, 0.30)", "popup": "#25252b",
        "text": "#f2f2f5", "muted": "#b4b3bd", "outline": "#86858f", "outline_var": "rgba(255, 255, 255, 0.18)",
        "accent": "#aa9ef0", "accent_b": "#c4a4dc", "on_accent": "#18142a",
        "accent_soft": "rgba(170, 158, 240, 0.14)", "accent_line": "rgba(170, 158, 240, 0.38)",
        "menu_sel": "rgba(170, 158, 240, 0.26)", "sep": "rgba(255, 255, 255, 0.07)",
        "failed": "#ff7b72", "failed_b": "#e5534b", "failed_bg": "rgba(255, 123, 114, 0.14)",
        "hover_pill": "rgba(255, 255, 255, 0.06)",
        "danger": "#f4a7a3", "warn": "#f5d38a",
        "shadow": "rgba(0, 0, 0, 90)", "ok": "#4cd694",
    },
    "light": {
        "base": "#f6f4fb",
        "blobs": [(0.08, 0.10, 0.75, (167, 139, 250, 120)),  # lavender
                  (0.95, 0.05, 0.70, (244, 160, 205, 110)),  # pink
                  (0.85, 0.95, 0.80, (110, 220, 200, 95)),   # mint
                  (0.25, 1.00, 0.65, (140, 185, 250, 100))], # sky
        "glass": "rgba(255, 255, 255, 0.50)", "glass_side": "rgba(255, 255, 255, 0.38)",
        "glass_hi": "rgba(255, 255, 255, 0.70)",
        "edge": "rgba(60, 40, 110, 0.12)", "edge_top": "rgba(255, 255, 255, 0.85)",
        "btn": "rgba(255, 255, 255, 0.60)", "btn_h": "rgba(255, 255, 255, 0.85)",
        "input": "rgba(255, 255, 255, 0.55)", "popup": "#ffffff",
        "text": "#1c1830", "muted": "#5a5470", "outline": "#8a849e", "outline_var": "rgba(60, 40, 110, 0.20)",
        "accent": "#6a4fd6", "accent_b": "#9a4fc9", "on_accent": "#ffffff",
        "accent_soft": "rgba(106, 79, 214, 0.12)", "accent_line": "rgba(106, 79, 214, 0.38)",
        "menu_sel": "rgba(106, 79, 214, 0.16)", "sep": "rgba(60, 40, 110, 0.09)",
        "failed": "#c62828", "failed_b": "#e53935", "failed_bg": "rgba(198, 40, 40, 0.10)",
        "hover_pill": "rgba(106, 79, 214, 0.06)",
        "danger": "#b3261e", "warn": "#8a5a00",
        "shadow": "rgba(60, 40, 110, 28)", "ok": "#1f9d68",
    },
}


def _icons(theme: str, c: dict) -> dict[str, str]:
    """Draw the small arrow / "…" glyphs used by spin boxes and combo boxes; returns stylesheet-ready paths.

    Drawn with QPainter (no SVG plugin needed) at 3x so they stay crisp on HiDPI screens.
    """
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF

    from ..core.paths import data_dir

    folder = data_dir() / "theme"
    folder.mkdir(parents=True, exist_ok=True)
    out: dict[str, str] = {}

    def make(name: str, w: int, h: int, draw) -> None:  # noqa: ANN001
        img = QImage(w * 3, h * 3, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["muted"] if not name.endswith("_hi") else c["text"]))
        p.scale(3, 3)
        draw(p)
        p.end()
        path = folder / f"{theme}_{name}.png"
        img.save(str(path))
        out[name] = path.as_posix()

    up = lambda p: p.drawPolygon(QPolygonF([QPointF(1, 5.5), QPointF(9, 5.5), QPointF(5, 1)]))  # noqa: E731
    down = lambda p: p.drawPolygon(QPolygonF([QPointF(1, 1), QPointF(9, 1), QPointF(5, 5.5)]))  # noqa: E731

    def dots(p) -> None:  # noqa: ANN001
        for x in (2.5, 8, 13.5):
            p.drawEllipse(QPointF(x, 3), 1.6, 1.6)

    def check(p) -> None:  # noqa: ANN001
        pen = QPen(QColor(c["on_accent"]), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(4, 8.3), QPointF(6.7, 11), QPointF(12, 5)]))

    make("check", 16, 16, check)
    for suffix in ("", "_hi"):
        make("up" + suffix, 10, 6, up)
        make("down" + suffix, 10, 6, down)
        make("dots" + suffix, 16, 6, dots)
    return out


def stylesheet(theme: str = "light") -> str:
    """Qt stylesheet for the ``light`` or ``dark`` theme (also draws the arrow / “…” glyphs)."""
    c = dict(PALETTES.get(theme, PALETTES["light"]))
    # names used by the structural rules below
    c.update(bg=c["base"], surface=c["glass_side"], card=c["popup"], border=c["edge"], hover=c["btn"],
             accent_hover=c["accent_b"], accent_text=c["on_accent"])
    try:
        ic = _icons(theme, c)
    except Exception:  # noqa: BLE001 - no QApplication / read-only profile: fall back to plain boxes
        ic = {}
    return _base(c) + (_controls(c, ic) if ic else "") + _aurora(c, ic.get("check", ""))


def _controls(c: dict, ic: dict) -> str:
    """Spin-box arrows (up/down) and the "…" box on combo boxes."""
    return f"""
QSpinBox, QDoubleSpinBox {{ padding-right: 26px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; border: none; border-left: 1px solid {c['border']}; background: {c['hover']}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 7px;
    border-bottom: 1px solid {c['border']}; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 7px; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {c['border']}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{ic['up']}"); width: 10px; height: 6px; }}
QSpinBox::up-arrow:hover, QDoubleSpinBox::up-arrow:hover {{ image: url("{ic['up_hi']}"); }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{ic['down']}"); width: 10px; height: 6px; }}
QSpinBox::down-arrow:hover, QDoubleSpinBox::down-arrow:hover {{ image: url("{ic['down_hi']}"); }}
QSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off, QSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off {{ image: none; }}

QComboBox {{ padding-right: 40px; }}
QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: top right; width: 32px; border: none;
    border-left: 1px solid {c['border']}; background: {c['hover']}; border-top-right-radius: 7px; border-bottom-right-radius: 7px; }}
QComboBox::drop-down:hover {{ background: {c['border']}; }}
QComboBox::down-arrow {{ image: url("{ic['dots']}"); border: none; width: 16px; height: 6px; margin: 0; }}
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{ image: url("{ic['dots_hi']}"); }}
QComboBox::down-arrow:disabled {{ image: url("{ic['dots']}"); }}
"""


def _base(c: dict) -> str:
    return f"""
* {{ font-size: 13px; }}
QWidget {{ background: {c['bg']}; color: {c['text']}; selection-background-color: {c['accent']}; selection-color: {c['accent_text']}; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px 6px; }}

#sidebar {{ background: {c['surface']}; border-right: 1px solid {c['border']}; }}
#sidebar QLabel#brand {{ background: transparent; font-size: 18px; font-weight: 700; padding: 18px 16px 10px 16px; }}
#sidebar QLabel#brandSub {{ background: transparent; color: {c['muted']}; padding: 0 16px 14px 16px; font-size: 11px; }}
QPushButton#nav {{ background: transparent; border: none; border-left: 3px solid transparent; border-radius: 0;
    text-align: left; padding: 12px 18px; color: {c['muted']}; font-size: 14px; }}
QPushButton#nav:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#nav:checked {{ background: {c['hover']}; color: {c['text']}; border-left: 3px solid {c['accent']}; font-weight: 600; }}

QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 22px; font-weight: 700; }}
QLabel#subtitle {{ color: {c['muted']}; }}
QLabel#muted {{ color: {c['muted']}; }}
QLabel#warn {{ color: #e8b04a; }}
QLabel#error {{ color: {c['danger']}; }}
QLabel#section {{ color: {c['muted']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}

QFrame#card, QGroupBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QGroupBox {{ margin-top: 14px; padding: 14px 12px 10px 12px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {c['muted']}; background: {c['bg']}; }}
QFrame#card QLabel, QGroupBox QLabel, QFrame#card QCheckBox, QGroupBox QCheckBox, QFrame#card QRadioButton {{ background: transparent; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 6px 9px; min-height: 18px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {c['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {c['muted']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: none; border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 5px solid {c['muted']}; width: 0; height: 0; margin-right: 8px; }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 6px;
    selection-background-color: {c['accent']}; outline: none; padding: 4px; }}
QComboBox QAbstractItemView::item {{ min-height: 24px; }}
QComboBox QAbstractItemView::item:disabled {{ color: {c['muted']}; }}

QPushButton {{ background: {c['hover']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 16px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['muted']}; background: {c['surface']}; }}
QPushButton#primary {{ background: {c['accent']}; border: 1px solid {c['accent']}; color: {c['accent_text']}; font-weight: 600; padding: 9px 22px; }}
QPushButton#primary:hover {{ background: {c['accent_hover']}; }}
QPushButton#primary:disabled {{ background: {c['border']}; border-color: {c['border']}; color: {c['muted']}; }}
QPushButton#danger {{ color: {c['danger']}; }}
QPushButton#flat {{ background: transparent; border: none; color: {c['accent']}; padding: 4px 8px; }}
QPushButton#seg {{ border-radius: 0; padding: 7px 18px; background: {c['input']}; }}
QPushButton#seg:checked {{ background: {c['accent']}; border-color: {c['accent']}; color: {c['accent_text']}; font-weight: 600; }}

QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {c['border']}; background: {c['input']}; }}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {c['accent']}; border: 4px solid {c['input']}; outline: 1px solid {c['accent']}; }}
QCheckBox::indicator:checked {{ border: 1px solid {c['accent']}; image: none; background: {c['accent']}; }}
QCheckBox::indicator:disabled {{ background: {c['surface']}; }}

QSlider::groove:horizontal {{ height: 5px; background: {c['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['text']}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}

QProgressBar {{ background: {c['input']}; border: none; border-radius: 6px; height: 12px; text-align: center; color: {c['text']}; font-size: 10px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 6px; }}

QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 10px; background: {c['card']}; top: -1px; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {c['muted']}; padding: 9px 18px; border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['accent']}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {c['text']}; }}
QTabWidget QWidget#tabPage {{ background: {c['card']}; }}

QListWidget, QTableWidget, QTreeWidget {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px; outline: none; alternate-background-color: {c['surface']}; }}
QListWidget::item {{ padding: 7px 10px; border-radius: 6px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {c['accent']}; color: {c['accent_text']}; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none; border-bottom: 1px solid {c['border']}; padding: 8px; font-weight: 600; }}
QTableWidget {{ gridline-color: transparent; }}
QTableWidget::item {{ padding: 4px 8px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background: {c['card']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c['accent']}; color: {c['accent_text']}; }}
QStatusBar {{ background: {c['surface']}; color: {c['muted']}; }}
QSplitter::handle {{ background: {c['border']}; }}

QLabel#drop {{ border: 2px dashed {c['border']}; border-radius: 12px; color: {c['muted']}; padding: 22px; }}
"""


def load_fonts() -> None:
    """Register the bundled fonts and make Plus Jakarta Sans the application font (needs a QApplication)."""
    from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication

    for f in sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    app = QGuiApplication.instance()
    if app is not None:
        font = QFont(FONT, 10)
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        app.setFont(font)


def _progress_margins() -> str:
    """One rule per queue row height (property ``row`` set by the queue page): the bar stays vertically centred."""
    return "\n".join(f'QTableWidget QProgressBar[row="{k}"] {{ margin: {6 + 9 * k}px 12px; }}'
                     for k in range(QUEUE_ROW_STEPS))


def _aurora(c: dict, check: str) -> str:
    """The Aurora layer: glass surfaces, accent, typography, menus, queue table (goes after the structural rules)."""
    tick = f'image: url("{check}");' if check else ""
    grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c['accent']}, stop:1 {c['accent_b']})"
    return f"""
* {{ font-family: "{FONT}"; }}
QWidget {{ background: transparent; color: {c['text']}; selection-background-color: {c['accent_soft']};
    selection-color: {c['text']}; }}
QDialog, QMessageBox, QComboBoxPrivateContainer {{ background: {c['popup']}; }}
QToolTip {{ background: {c['popup']}; color: {c['text']}; border: 1px solid {c['edge']}; border-radius: 8px; padding: 5px 8px; }}

/* ---------- 30%: glass sidebar ---------- */
#sidebar {{ background: {c['glass_side']}; border: none; border-right: 1px solid {c['edge']}; }}
#sidebar QLabel#brand {{ font-family: "{TITLE_FONT}"; font-size: 17px; font-weight: 700; letter-spacing: 1.5px;
    padding: 6px 0 4px 0; }}
#sidebar QLabel#brandSub {{ color: {c['muted']}; padding: 0 0 16px 0; font-size: 11px; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 11px; margin: 1px 10px;
    padding: 11px 14px; text-align: left; color: {c['muted']}; font-size: 14px; font-weight: 500; }}
QPushButton#nav:hover {{ background: transparent; color: {c['text']}; border: none; }}
QPushButton#nav:checked {{ background: transparent; color: {c['text']}; font-weight: 700; border: none; }}
#navHover {{ background: {c['hover_pill']}; border: 1px solid transparent; border-radius: 11px; }}
#navActive {{ background: {c['accent_soft']}; border: 1px solid {c['accent_line']}; border-radius: 11px; }}
QPushButton#themeToggle {{ margin: 6px 12px 4px 12px; padding: 8px 12px; border-radius: 11px; text-align: left;
    color: {c['muted']}; background: {c['btn']}; border: 1px solid {c['edge']}; }}

/* ---------- macOS-style window buttons ---------- */
QPushButton#tlClose, QPushButton#tlMin, QPushButton#tlMax {{ min-width: 12px; max-width: 12px; min-height: 12px;
    max-height: 12px; padding: 0; border-radius: 6px; font-size: 9px; font-weight: 800; }}
QPushButton#tlClose {{ background: #ff5f57; border: 1px solid #e0443e; color: rgba(90, 0, 0, 0.75); }}
QPushButton#tlMin {{ background: #febc2e; border: 1px solid #dea123; color: rgba(110, 60, 0, 0.75); }}
QPushButton#tlMax {{ background: #28c840; border: 1px solid #1aab29; color: rgba(0, 80, 0, 0.75); }}
QPushButton#tlClose[inactive="true"], QPushButton#tlMin[inactive="true"], QPushButton#tlMax[inactive="true"] {{
    background: {c['outline_var']}; border: 1px solid transparent; }}

/* ---------- typography ---------- */
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 26px; font-weight: 800; letter-spacing: -0.5px; }}
QLabel#subtitle, QLabel#muted {{ color: {c['muted']}; }}
QLabel#section {{ color: {c['accent']}; font-size: 11px; font-weight: 700; letter-spacing: 1.2px; }}
QLabel#warn {{ color: {c['warn']}; }}
QLabel#error {{ color: {c['danger']}; }}

/* ---------- 30%: glass cards ---------- */
QFrame#card, QGroupBox {{ background: {c['glass']}; border: 1px solid {c['edge']}; border-top: 1px solid {c['edge_top']};
    border-radius: 18px; }}
QGroupBox::title {{ background: transparent; color: {c['muted']}; }}
QTabWidget::pane {{ background: {c['glass']}; border: 1px solid {c['edge']}; border-radius: 18px; }}
QTabWidget QWidget#tabPage {{ background: transparent; }}

/* ---------- buttons ---------- */
QPushButton {{ background: {c['btn']}; border: 1px solid {c['edge']}; border-top: 1px solid {c['edge_top']};
    border-radius: 12px; padding: 8px 16px; font-weight: 500; }}
QPushButton:hover {{ background: {c['btn_h']}; }}
QPushButton:pressed {{ background: {c['glass']}; padding-top: 9px; padding-bottom: 7px; }}
QPushButton:disabled {{ color: {c['outline']}; background: {c['glass']}; border-color: {c['edge']}; }}
/* 10%: accent */
QPushButton#primary {{ background: {grad}; color: {c['on_accent']}; border: none; font-weight: 700; padding: 10px 28px; }}
QPushButton#primary:hover {{ background: {c['accent_b']}; }}
QPushButton#primary:disabled {{ background: {c['glass_hi']}; color: {c['muted']}; }}
QPushButton#danger {{ color: {c['danger']}; }}
QPushButton#danger:hover {{ border: 1px solid {c['danger']}; }}
QPushButton#flat {{ background: transparent; border: none; color: {c['accent']}; }}
QPushButton#seg {{ border-radius: 0; padding: 8px 18px; background: {c['input']}; border: 1px solid {c['edge']}; }}
QPushButton#seg:checked {{ background: {c['accent_soft']}; color: {c['text']}; border: 1px solid {c['accent_line']};
    font-weight: 700; }}
QPushButton#seg[compact="true"] {{ padding: 8px 12px; }}
QPushButton[compact="true"] {{ padding: 8px 10px; }}
QToolButton {{ background: {c['btn']}; border: 1px solid {c['edge']}; border-top: 1px solid {c['edge_top']};
    border-radius: 12px; padding: 7px 12px; font-weight: 600; }}
QToolButton:hover {{ background: {c['btn_h']}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

/* ---------- fields ---------- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background: {c['input']};
    border: 1px solid {c['edge']}; border-radius: 11px; padding: 7px 10px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {c['accent_line']};
    background: {c['glass_hi']}; }}
QComboBox::drop-down, QSpinBox::up-button, QSpinBox::down-button {{ background: transparent; border: none; }}
QComboBox QAbstractItemView {{ background: {c['popup']}; border: 1px solid {c['edge']}; border-radius: 10px; padding: 4px;
    selection-background-color: {c['accent_soft']}; selection-color: {c['text']}; }}
QCheckBox, QRadioButton {{ spacing: 8px; padding-right: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ background: {c['input']}; border: 1px solid {c['outline']}; }}
QCheckBox::indicator {{ border-radius: 6px; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border: 1px solid {c['accent']}; {tick} }}
QListWidget::indicator, QTableWidget::indicator {{ width: 16px; height: 16px; border-radius: 6px; background: {c['input']};
    border: 1px solid {c['outline']}; }}
QListWidget::indicator:checked, QTableWidget::indicator:checked {{ background: {c['accent']}; border: 1px solid {c['accent']}; {tick} }}

/* ---------- lists, table, progress ---------- */
QListWidget, QTableWidget, QTreeWidget {{ background: {c['glass']}; border: 1px solid {c['edge']}; border-radius: 16px;
    alternate-background-color: transparent; }}
QListWidget::item {{ border-radius: 10px; padding: 7px 10px; }}
QListWidget::item:hover, QTableWidget::item:hover {{ background: {c['hover_pill']}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
/* queue: header and content centred in each column; soft vertical line between columns */
QTableWidget::item {{ padding-left: 10px; padding-right: 10px; border: none; border-right: 1px solid {c['sep']}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: {c['muted']}; border: none; border-right: 1px solid {c['sep']};
    border-bottom: 1px solid {c['edge']}; padding: 9px 10px; font-weight: 600; }}
QTableWidget QProgressBar {{ margin: 6px 12px; }}
{_progress_margins()}
/* queue: failed or cancelled item — red bar (the row text is red too) */
QTableWidget QProgressBar[failed="true"] {{ background: {c['failed_bg']}; border: 1px solid {c['failed']}; color: {c['failed']}; }}
QTableWidget QProgressBar[failed="true"]::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 {c['failed_b']}, stop:1 {c['failed']}); border-radius: 6px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QProgressBar {{ background: {c['input']}; border: 1px solid {c['edge']}; border-radius: 7px; color: {c['text']}; }}
QProgressBar::chunk {{ background: {grad}; border-radius: 6px; }}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['accent']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['input']}; border: 1px solid {c['edge']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {grad}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #ffffff; border: 1px solid {c['accent_line']}; width: 16px; height: 16px;
    margin: -6px 0; border-radius: 8px; }}

/* ---------- scrolling and menus ---------- */
QScrollBar:vertical, QScrollBar:horizontal {{ background: transparent; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {c['outline_var']}; border-radius: 4px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {c['outline']}; }}
/* menus: rounded glass, separated groups and a clear highlight under the mouse */
QMenu {{ background: {c['popup']}; border: 1px solid {c['edge']}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ border-radius: 8px; padding: 8px 28px 8px 14px; margin: 1px 0; border: 1px solid transparent; }}
QMenu::item:selected {{ background: {c['menu_sel']}; border: 1px solid {c['accent_line']}; color: {c['text']}; }}
QMenu::item:disabled {{ color: {c['outline']}; background: transparent; border: 1px solid transparent; }}
QMenu::separator {{ height: 1px; background: {c['edge']}; margin: 6px 10px; }}
QLabel#drop {{ border: 2px dashed {c['outline_var']}; border-radius: 18px; color: {c['muted']}; }}
"""
