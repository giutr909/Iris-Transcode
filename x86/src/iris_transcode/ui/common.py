"""Small reusable widgets and helpers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PyQt5.QtCore import QSignalBlocker, Qt
from PyQt5.QtCore import pyqtSignal as Signal
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr


class FormLayout(QFormLayout):
    """QFormLayout with ``setRowVisible`` (added to Qt only in 6.4) for the Qt 5 legacy edition.

    Merely hiding a row's widgets in Qt 5 leaves its spacing behind, so hidden rows are taken out of the
    layout (``takeRow``) and put back at their original position when shown again.
    """

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self._order: list[QWidget | QLayout] = []  # fields in their original order
        self._hidden: dict[int, tuple[QWidget | None, QWidget | QLayout]] = {}  # id(field) -> (label, field)

    def _snapshot(self) -> None:
        """Record the order of rows present now (rows added later are appended)."""
        for row in range(self.rowCount()):
            item = self.itemAt(row, QFormLayout.ItemRole.FieldRole) or self.itemAt(row, QFormLayout.ItemRole.SpanningRole)
            field = item and (item.widget() or item.layout())
            if field is not None and field not in self._order:
                self._order.append(field)

    @staticmethod
    def _show(field: QWidget | QLayout, visible: bool) -> None:
        if isinstance(field, QWidget):
            field.setVisible(visible)
            return
        for idx in range(field.count()):
            item = field.itemAt(idx)
            if item is not None and item.widget() is not None:
                item.widget().setVisible(visible)

    def setRowVisible(self, field: QWidget | QLayout, visible: bool) -> None:  # noqa: N802 - Qt naming
        self._snapshot()
        key = id(field)
        if not visible and key not in self._hidden:
            lab = self.labelForField(field)
            row, _role = self.getLayoutPosition(field) if isinstance(field, QLayout) else self.getWidgetPosition(field)
            if row < 0:
                return  # not in this layout
            result = self.takeRow(field)
            if result.labelItem is not None and result.labelItem.widget() is not None:
                lab = result.labelItem.widget()
            if lab is not None:
                lab.hide()
            self._show(field, False)
            self._hidden[key] = (lab, field)
        elif visible and key in self._hidden:
            lab, fld = self._hidden.pop(key)
            pos = self._order.index(fld) if fld in self._order else self.rowCount()
            row = sum(1 for f in self._order[:pos] if id(f) not in self._hidden)
            if lab is not None:
                self.insertRow(row, lab, fld)
                lab.show()
            else:
                self.insertRow(row, fld)
            self._show(fld, True)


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
