"""Window chrome of the Aurora look: painted background, frameless window with macOS-style buttons,
animated sidebar highlight, soft shadows and the app-wide animations (windows, menus, dialogs, pages,
status texts, progress bars)."""

from __future__ import annotations

import sys

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QBrush, QColor, QCursor, QPainter, QPalette, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QWidget,
)

from .theme import PALETTES

# animation lengths (ms) — every movement uses an OutCubic curve
DUR = {"window": 240, "close": 170, "menu": 140, "dialog": 200, "page": 220, "notice": 320, "progress": 350,
       "pill": 320, "hover": 220, "fade": 180}
_EASE = QEasingCurve.Type.OutCubic


# ----------------------------------------------------------------------------- animation helpers
def animate(target: QObject, prop: bytes, start, end, ms: int, done=None) -> QPropertyAnimation:  # noqa: ANN001
    """Run a one-shot property animation (deleted when it stops)."""
    a = QPropertyAnimation(target, prop, target)
    a.setDuration(ms)
    a.setStartValue(start)
    a.setEndValue(end)
    a.setEasingCurve(_EASE)
    if done:
        a.finished.connect(done)
    a.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return a


def fade_in(w: QWidget, ms: int, start: float = 0.0) -> None:
    """Fade a child widget in through a temporary opacity effect (skipped if it already has another effect)."""
    eff = w.graphicsEffect()
    if eff is not None and not isinstance(eff, QGraphicsOpacityEffect):
        return
    eff = QGraphicsOpacityEffect(w)
    eff.setOpacity(start)
    w.setGraphicsEffect(eff)
    animate(eff, b"opacity", start, 1.0, ms, lambda: w.setGraphicsEffect(None))


def fade_window(w: QWidget, end: float, ms: int, done=None) -> None:  # noqa: ANN001
    """Animate the opacity of a top-level window."""
    animate(w, b"windowOpacity", w.windowOpacity(), end, ms, done)


class FadeLabel(QLabel):
    """QLabel whose new text appears smoothly (status lines, warnings, errors, completions)."""

    def setText(self, text: str) -> None:  # noqa: N802
        changed = bool(text) and text != self.text()
        super().setText(text)
        if changed and self.isVisible():
            fade_in(self, DUR["notice"], 0.15)


def smooth_progress(pb: QProgressBar) -> None:
    """Make the bar glide to each new value instead of jumping (going back or hidden = immediate)."""
    if getattr(pb, "_smooth", False):
        return
    pb._smooth = True  # noqa: SLF001
    plain = pb.setValue
    anim = QVariantAnimation(pb)
    anim.setDuration(DUR["progress"])
    anim.setEasingCurve(_EASE)
    anim.valueChanged.connect(lambda v: plain(int(v)))

    def set_value(v) -> None:  # noqa: ANN001
        v = int(v)
        anim.stop()
        if not pb.isVisible() or v < pb.value():
            plain(v)
            return
        anim.setStartValue(pb.value())
        anim.setEndValue(v)
        anim.start()

    pb.setValue = set_value


class AppPolish(QObject):
    """App-wide event filter: rounded glass menus that fade in, dialogs that fade in, smooth progress bars."""

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        t = ev.type()
        if t == QEvent.Type.Polish:
            if isinstance(obj, QMenu):
                obj.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                obj.setWindowFlags(obj.windowFlags() | Qt.WindowType.FramelessWindowHint
                                   | Qt.WindowType.NoDropShadowWindowHint)
            elif isinstance(obj, QProgressBar):
                smooth_progress(obj)
        elif t == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            if isinstance(obj, QMenu):
                obj.setWindowOpacity(0.0)
                fade_window(obj, 1.0, DUR["menu"])
            elif isinstance(obj, QDialog):
                obj.setWindowOpacity(0.0)
                fade_window(obj, 1.0, DUR["dialog"])
        return False


def install_app_polish(app: QApplication) -> None:
    """Install :class:`AppPolish` once on the application."""
    if getattr(app, "_aurora_polish", None) is None:
        app._aurora_polish = AppPolish(app)  # noqa: SLF001
        app.installEventFilter(app._aurora_polish)  # noqa: SLF001


# ----------------------------------------------------------------------------- layout helpers
def align_form_labels(root: QWidget) -> None:
    """Form labels vertically centred on their field (keeps each form's horizontal alignment)."""
    for f in root.findChildren(QFormLayout):
        horiz = f.labelAlignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        f.setLabelAlignment(horiz | Qt.AlignmentFlag.AlignVCenter)


def wrap_long_checkboxes(root: QWidget, max_width: int = 340) -> None:
    """Break a check box text that is wider than ``max_width`` into two lines (near the middle)."""
    for cb in root.findChildren(QCheckBox):
        t = cb.text()
        if "\n" in t or " " not in t or cb.sizeHint().width() <= max_width:
            continue
        mid = len(t) // 2
        cut = min((i for i, ch in enumerate(t) if ch == " "), key=lambda i: abs(i - mid))
        cb.setText(t[:cut] + "\n" + t[cut + 1:])


def add_shadow(w: QWidget, color: str) -> QGraphicsDropShadowEffect:
    """Soft neutral shadow under a card (no coloured glow)."""
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(28)
    eff.setOffset(0, 6)
    eff.setColor(rgba(color))
    w.setGraphicsEffect(eff)
    return eff


def rgba(text: str) -> QColor:
    """QColor from ``rgba(r, g, b, a)`` (a in 0–255 or 0–1) or ``#rrggbb``."""
    if not text.startswith("rgba"):
        return QColor(text)
    r, g, b, a = (float(x) for x in text[text.index("(") + 1:-1].split(","))
    return QColor(int(r), int(g), int(b), int(a * 255) if a <= 1 else int(a))


# ----------------------------------------------------------------------------- background
class AuroraBackground(QWidget):
    """Paints the base colour plus the soft light blobs behind every other widget of the window."""

    def __init__(self, root: QWidget, theme: str) -> None:
        super().__init__(root)
        self.theme = theme
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        root.installEventFilter(self)
        self.setGeometry(root.rect())
        self.lower()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        if ev.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
            self.lower()
        return False

    def paintEvent(self, _e) -> None:  # noqa: N802, ANN001
        c = PALETTES.get(self.theme, PALETTES["light"])
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(c["base"]))
        span = max(w, h)
        for x, y, r, (cr, cg, cb, ca) in c["blobs"]:
            g = QRadialGradient(QPointF(x * w, y * h), r * span)
            g.setColorAt(0.0, QColor(cr, cg, cb, ca))
            g.setColorAt(0.45, QColor(cr, cg, cb, int(ca * 0.45)))
            g.setColorAt(1.0, QColor(cr, cg, cb, 0))
            p.fillRect(self.rect(), QBrush(g))
        p.end()


# ----------------------------------------------------------------------------- sidebar highlight
class NavPills(QObject):
    """Two rounded “pills” behind the sidebar buttons: one follows the mouse (fades), one marks the page."""

    def __init__(self, side: QWidget, buttons: list[QPushButton]) -> None:
        super().__init__(side)
        self.side, self.buttons = side, buttons
        self.active = QFrame(side)
        self.active.setObjectName("navActive")
        self.hover = QFrame(side)
        self.hover.setObjectName("navHover")
        for w in (self.hover, self.active):
            w.lower()
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.fade = QGraphicsOpacityEffect(self.hover)
        self.fade.setOpacity(0.0)
        self.hover.setGraphicsEffect(self.fade)
        self.a_hover = QPropertyAnimation(self.hover, b"geometry", self)
        self.a_active = QPropertyAnimation(self.active, b"geometry", self)
        self.a_fade = QPropertyAnimation(self.fade, b"opacity", self)
        for a, ms in ((self.a_hover, DUR["hover"]), (self.a_active, DUR["pill"]), (self.a_fade, DUR["fade"])):
            a.setDuration(ms)
            a.setEasingCurve(_EASE)
        for b in buttons:
            b.installEventFilter(self)
            b.toggled.connect(lambda on, b=b: on and self._page_changed(b))
        self.a_active.finished.connect(self.snap)  # end exactly on the button, even if the layout moved meanwhile
        side.installEventFilter(self)
        QTimer.singleShot(0, self.snap)

    @staticmethod
    def _rect(b: QPushButton):  # noqa: ANN205
        return b.geometry().adjusted(10, 1, -10, -1)

    def snap(self) -> None:
        cur = next((b for b in self.buttons if b.isChecked()), self.buttons[0])
        self.active.setGeometry(self._rect(cur))
        self.hover.setGeometry(self._rect(cur))

    def _page_changed(self, b: QPushButton) -> None:
        if self.side.isVisible():
            self._slide(self.a_active, self.active, b)
        else:  # not laid out yet: no animation, just place it
            QTimer.singleShot(0, self.snap)

    def _slide(self, anim: QPropertyAnimation, w: QWidget, b: QPushButton) -> None:
        anim.stop()
        anim.setStartValue(w.geometry())
        anim.setEndValue(self._rect(b))
        anim.start()

    def _fade_to(self, value: float) -> None:
        self.a_fade.stop()
        self.a_fade.setStartValue(self.fade.opacity())
        self.a_fade.setEndValue(value)
        self.a_fade.start()

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        t = ev.type()
        if (obj is self.side and t in (QEvent.Type.Resize, QEvent.Type.Show)) or                 (obj in self.buttons and t in (QEvent.Type.Move, QEvent.Type.Resize)):
            # layout settled / changed: put the pills back on their buttons (unless one is sliding)
            if self.a_active.state() != QAbstractAnimation.State.Running:
                QTimer.singleShot(0, self.snap)
        elif t == QEvent.Type.Enter and obj in self.buttons:
            if self.fade.opacity() < 0.05:
                self.hover.setGeometry(self._rect(obj))
            else:
                self._slide(self.a_hover, self.hover, obj)
            self._fade_to(1.0)
        elif t == QEvent.Type.Leave and obj in self.buttons:
            QTimer.singleShot(40, lambda: None if any(b.underMouse() for b in self.buttons) else self._fade_to(0.0))
        return False


# ----------------------------------------------------------------------------- frameless window
class _LightButton(QPushButton):
    """One round window button. The glyph (× − +) is drawn with lines on the exact centre of the circle, so it
    stays centred whatever the font or the screen scaling (a text glyph sits on the font's baseline instead)."""

    def __init__(self, glyph: str) -> None:
        super().__init__()
        self.glyph = glyph  # "close" | "min" | "max"
        self.show_glyph = False

    def set_glyph_visible(self, on: bool) -> None:
        if on != self.show_glyph:
            self.show_glyph = on
            self.update()

    def paintEvent(self, e) -> None:  # noqa: N802, ANN001
        super().paintEvent(e)  # the coloured circle comes from the stylesheet
        if not self.show_glyph or self.property("inactive"):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.palette().color(QPalette.ColorRole.ButtonText))
        pen.setWidthF(1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = QRectF(self.rect())
        c = r.center()
        d = r.width() * 0.22  # half the stroke length (≈ 2.6 px on the 12 px button)
        if self.glyph == "close":
            p.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
            p.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))
        else:
            d *= 1.2
            p.drawLine(QPointF(c.x() - d, c.y()), QPointF(c.x() + d, c.y()))
            if self.glyph == "max":
                p.drawLine(QPointF(c.x(), c.y() - d), QPointF(c.x(), c.y() + d))
        p.end()


class TrafficLights(QWidget):
    """macOS-style window buttons (close / minimise / maximise): glyphs on hover, grey when inactive."""

    def __init__(self, win: QWidget, on_close, on_minimize) -> None:  # noqa: ANN001
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.btns: list[_LightButton] = []
        for name, glyph, fn in (("tlClose", "close", on_close), ("tlMin", "min", on_minimize),
                                ("tlMax", "max", self.toggle_max)):
            b = _LightButton(glyph)
            b.setObjectName(name)
            b.setCursor(Qt.CursorShape.ArrowCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(fn)
            lay.addWidget(b)
            self.btns.append(b)
        win.installEventFilter(self)

    def toggle_max(self) -> None:
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def enterEvent(self, _e) -> None:  # noqa: N802, ANN001
        for b in self.btns:
            b.set_glyph_visible(True)

    def leaveEvent(self, _e) -> None:  # noqa: N802, ANN001
        for b in self.btns:
            b.set_glyph_visible(False)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        if ev.type() in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate):
            inactive = ev.type() == QEvent.Type.WindowDeactivate
            for b in self.btns:
                b.setProperty("inactive", inactive)
                b.style().unpolish(b)
                b.style().polish(b)
                b.update()
        return False


class FramelessHelper(QObject):
    """Move (drag areas; double-click maximises) and resize (window edges) a frameless window."""

    MARGIN = 6

    def __init__(self, win: QWidget, drag_areas: list[QWidget]) -> None:
        super().__init__(win)
        self.win, self.drag = win, set(drag_areas)
        self.cursor_set = False
        for w in self.drag:
            w.installEventFilter(self)
        QApplication.instance().installEventFilter(self)

    def _edges(self, gpos):  # noqa: ANN001, ANN202
        """(Qt edge flags, {"L","R","T","B"}) under the cursor, or None away from the border."""
        if self.win.isMaximized():
            return None
        p, r, m = self.win.mapFromGlobal(gpos), self.win.rect(), self.MARGIN
        if not r.adjusted(-1, -1, 1, 1).contains(p):
            return None
        names = set()
        if p.x() <= m:
            names.add("L")
        elif p.x() >= r.width() - m:
            names.add("R")
        if p.y() <= m:
            names.add("T")
        elif p.y() >= r.height() - m:
            names.add("B")
        if not names:
            return None
        edge = {"L": Qt.Edge.LeftEdge, "R": Qt.Edge.RightEdge, "T": Qt.Edge.TopEdge, "B": Qt.Edge.BottomEdge}
        flag = None
        for n in names:
            flag = edge[n] if flag is None else flag | edge[n]
        return flag, names

    def _cursor(self, hit) -> None:  # noqa: ANN001
        if hit is None:
            if self.cursor_set:
                QApplication.restoreOverrideCursor()
                self.cursor_set = False
            return
        n = hit[1]
        if n in ({"L", "T"}, {"R", "B"}):
            shape = Qt.CursorShape.SizeFDiagCursor
        elif n in ({"R", "T"}, {"L", "B"}):
            shape = Qt.CursorShape.SizeBDiagCursor
        elif n & {"L", "R"}:
            shape = Qt.CursorShape.SizeHorCursor
        else:
            shape = Qt.CursorShape.SizeVerCursor
        if self.cursor_set:
            QApplication.changeOverrideCursor(QCursor(shape))
        else:
            QApplication.setOverrideCursor(QCursor(shape))
            self.cursor_set = True

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802, ANN001
        t = ev.type()
        if t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.win:
            return False
        if t == QEvent.Type.MouseMove and not ev.buttons():
            self._cursor(self._edges(QCursor.pos()))
        elif t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            hit = self._edges(QCursor.pos())
            handle = self.win.windowHandle()
            if hit is not None and handle is not None:
                handle.startSystemResize(hit[0])
                return True
            if obj in self.drag and handle is not None:
                handle.startSystemMove()
                return True
        elif t == QEvent.Type.MouseButtonDblClick and obj in self.drag:
            self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()
            return True
        return False


def round_corners(win: QWidget) -> None:
    """Windows 11: rounded corners and the system shadow for the frameless window (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(win.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:  # noqa: BLE001 - older Windows: square corners
        pass
