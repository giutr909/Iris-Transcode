"""Application stylesheet (dark and light) built from a small colour palette."""

from __future__ import annotations

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#13151a", "surface": "#1b1e25", "card": "#222630", "border": "#303544", "text": "#e7e9ee",
        "muted": "#8b91a1", "accent": "#5b8cff", "accent_hover": "#7aa0ff", "accent_text": "#ffffff",
        "danger": "#ff6b6b", "ok": "#4cd694", "input": "#171a20", "hover": "#2a2f3c",
    },
    "light": {
        "bg": "#f4f5f8", "surface": "#ffffff", "card": "#ffffff", "border": "#d9dce4", "text": "#1c1f27",
        "muted": "#6b7285", "accent": "#3b6cf0", "accent_hover": "#5a85f5", "accent_text": "#ffffff",
        "danger": "#d64545", "ok": "#1f9d68", "input": "#f1f3f8", "hover": "#e8ebf3",
    },
}


def _icons(theme: str, c: dict[str, str]) -> dict[str, str]:
    """Draw the small arrow / "…" glyphs used by spin boxes and combo boxes; returns stylesheet-ready paths.

    Drawn with QPainter (no SVG plugin needed) at 3x so they stay crisp on HiDPI screens.
    """
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF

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

    for suffix in ("", "_hi"):
        make("up" + suffix, 10, 6, up)
        make("down" + suffix, 10, 6, down)
        make("dots" + suffix, 16, 6, dots)
    return out


def stylesheet(theme: str = "dark") -> str:
    """Qt stylesheet for the ``dark`` or ``light`` theme (also draws the arrow / “…” glyphs)."""
    c = PALETTES.get(theme, PALETTES["dark"])
    try:
        ic = _icons(theme, c)
    except Exception:  # noqa: BLE001 - no QApplication / read-only profile: fall back to plain boxes
        ic = {}
    return _base(c) + (_controls(c, ic) if ic else "")


def _controls(c: dict[str, str], ic: dict[str, str]) -> str:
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


def _base(c: dict[str, str]) -> str:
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
