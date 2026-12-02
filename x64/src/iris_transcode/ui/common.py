"""Small reusable widgets and helpers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr


def fill_combo(combo: QComboBox, items: Iterable[tuple[object, str]], current: object | None = None) -> None:
    """Replace the combo content with ``(data, label)`` pairs, keeping ``current`` if still present."""
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(10)
    with QSignalBlocker(combo):
        keep = current if current is not None else combo.currentData()
        combo.clear()
        for data, label in items:
            combo.addItem(tr(label), data)
        idx = combo.findData(keep) if keep is not None else -1
        combo.setCurrentIndex(idx if idx >= 0 else 0)


def set_item_enabled(combo: QComboBox, data: object, enabled: bool, reason: str = "") -> None:
    """Enable/disable one entry of a combo box (with a tooltip explaining why)."""
    idx = combo.findData(data)
    item = combo.model().item(idx) if idx >= 0 else None
    if item is not None:
        item.setEnabled(enabled)
        item.setToolTip("" if enabled else tr(reason))


def select_data(combo: QComboBox, data: object) -> bool:
    """Select the combo entry whose data equals ``data`` without emitting signals."""
    idx = combo.findData(data)
    if idx >= 0:
        with QSignalBlocker(combo):
            combo.setCurrentIndex(idx)
        return True
    return False


def card(layout: QVBoxLayout | QHBoxLayout | None = None) -> QFrame:
    """A rounded panel (``QFrame#card``) holding ``layout``."""
    f = QFrame()
    f.setObjectName("card")
    if layout is not None:
        f.setLayout(layout)
    return f


def label(text: str, name: str = "", wrap: bool = False, fade: bool = False) -> QLabel:
    """A translated QLabel with an optional style name (title, subtitle, muted, warn...).

    ``fade=True``: new texts appear smoothly (status lines, warnings, errors, completions).
    """
    from .chrome import FadeLabel

    lb = (FadeLabel if fade else QLabel)(tr(text))
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


class FolderPicker(QWidget):
    """Line edit + browse button for choosing a directory."""

    changed = Signal(str)

    def __init__(self, path: str = "") -> None:
        super().__init__()
        self.edit = QLineEdit(path)
        self.edit.textChanged.connect(self.changed)
        btn = QPushButton(tr("Procurar…"))
        btn.clicked.connect(self._browse)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(btn)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Escolher pasta"), self.edit.text())
        if d:
            self.edit.setText(d)

    def path(self) -> str:
        return self.edit.text().strip()

    def set_path(self, p: str) -> None:
        self.edit.setText(p)


class Segmented(QWidget):
    """Exclusive segmented control (looks like tabs of buttons)."""

    changed = Signal(str)

    def __init__(self, options: Sequence[tuple[str, str]]) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._buttons: dict[str, QPushButton] = {}
        for i, (key, text) in enumerate(options):
            b = QPushButton(tr(text))
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_value(k, emit=True))
            lay.addWidget(b)
            self._buttons[key] = b
            if i == 0:
                b.setChecked(True)
        self._value = options[0][0]

    def value(self) -> str:
        return self._value

    def set_value(self, key: str, emit: bool = False) -> None:
        if key not in self._buttons:
            return
        for k, b in self._buttons.items():
            b.setChecked(k == key)
        changed = key != self._value
        self._value = key
        if emit and changed:
            self.changed.emit(key)
