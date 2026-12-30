"""Compare two loaded meshes in one physical frame and one camera."""

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QThreadPool, Signal
from PySide6.QtGui import QMatrix4x4
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from .difference import compare, overlay
from .i18n import number, tr
from .rendercache import projected_bounds
from .viewport import View

BLUE = (0.32, 0.72, 1.0)
AMBER = (1.0, 0.62, 0.24)
GREEN = (0.24, 0.94, 0.58)
RED = (1.0, 0.31, 0.34)


class CompareView(View):
    """Reuse the viewport's camera and shaders, keeping each mesh resident."""

    def __init__(self):
        super().__init__()
        self.mode = "overlay"
        self.meshes = {}
        self.setFocusPolicy(Qt.StrongFocus)

    def set_result(self, result, reset=False):
        self.meshes = {key: getattr(result, key) for key in ("a", "b", "added", "removed")}
        if reset:
            self.fit()
        self.update()

    def fit(self):
        if not getattr(self, "meshes", None):
            return super().fit()
        bounds = [projected_bounds(self.meshes[key], self.rot) for key in ("a", "b")]
        lo, hi = np.min([b[0] for b in bounds], axis=0), np.max([b[1] for b in bounds], axis=0)
        scale = 0.8 * min(np.array([self.width(), self.height()]) / np.maximum(hi - lo, 0.001))
        self.zoom = float(scale / max(1, min(self.width(), self.height())))
        self.pan = QPointF(-float(lo[0] + hi[0]), float(lo[1] + hi[1])) * (0.5 * float(scale))
        self.update()

    def paintGL(self):
        g = self.gl
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(True)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        if not self.meshes:
            return
        matrix = QMatrix4x4()
        matrix.ortho(0, self.width(), self.height(), 0, -2.0, 2.0)
        matrix.translate(self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y(), 0)
        scale = self.zoom * min(self.width(), self.height())
        matrix.scale(scale, -scale, 1.0)
        rotation = QMatrix4x4()
        rotation.rotate(self.rot)
        g.glUseProgram(self.program)
        for key, value in (("mvp", matrix * rotation), ("rotation", rotation)):
            g.glUniformMatrix4fv(
                g.glGetUniformLocation(self.program, key), 1, False, value.data()
            )
        g.glUniform1f(g.glGetUniformLocation(self.program, "sectionZ"), 2.0)
        g.glUniform1f(g.glGetUniformLocation(self.program, "gloss"), 0.28)
        layers = {
            "a": (("a", BLUE),),
            "b": (("b", AMBER),),
            "overlay": (("a", BLUE), ("b", AMBER)),
            "difference": (("removed", RED), ("added", GREEN)),
        }
        # A depth pass prevents hidden triangles contributing color. Overlay keeps
        # independent depth per model. The two solid differences share one depth.
        if self.mode == "difference":
            g.glColorMask(False, False, False, False)
            for key, _ in layers[self.mode]:
                if len(self.meshes[key]):
                    self.cache.bind(g, self.meshes[key], None, None)
                    g.glDrawArrays(g.GL_TRIANGLES, 0, 3 * len(self.meshes[key]))
            g.glColorMask(True, True, True, True)
        for key, tint in layers[self.mode]:
            count = 3 * len(self.meshes[key])
            if not count:
                continue
            self.cache.bind(g, self.meshes[key], None, None)
            g.glUniform3f(g.glGetUniformLocation(self.program, "tint"), *tint)
            if self.mode == "overlay":
                g.glClear(g.GL_DEPTH_BUFFER_BIT)
            if self.mode != "difference":
                g.glColorMask(False, False, False, False)
                g.glDrawArrays(g.GL_TRIANGLES, 0, count)
                g.glColorMask(True, True, True, True)
            g.glDepthFunc(g.GL_EQUAL)
            if self.mode == "overlay":
                g.glEnable(g.GL_BLEND)
                g.glBlendColor(0, 0, 0, 0.56)
                g.glBlendFuncSeparate(
                    g.GL_CONSTANT_ALPHA, g.GL_ONE_MINUS_CONSTANT_ALPHA, g.GL_ONE, g.GL_ZERO
                )
            g.glDrawArrays(g.GL_TRIANGLES, 0, count)
            if self.mode == "overlay":
                g.glDisable(g.GL_BLEND)
            g.glDepthFunc(g.GL_LESS)
        g.glUseProgram(0)


class Calculation(QObject):
    finished = Signal(object, str)

    def run(self, function, models, original):
        try:
            result = function(*models, original=original)
        except (ValueError, RuntimeError, MemoryError, OverflowError) as exc:
            self.finished.emit(None, str(exc))
        else:
            self.finished.emit(result, result.error)


def label(text, color=None):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setText(text)
    if color:
        item.setStyleSheet(f"color: {color}; font-weight: 600;")
    return item


class CompareDialog(QDialog):
    def __init__(self, parent, name_a, model_a, name_b, model_b):
        super().__init__(parent)
        self.setWindowTitle(tr("Modelle vergleichen"))
        self.setObjectName("comparison")
        self.setStyleSheet("""
            QDialog#comparison {background:#15161a;}
            QDialog#comparison QPushButton {padding:5px 9px;}
            QDialog#comparison QPushButton:checked {background:#493329;color:#ffc398;}
            QDialog#comparison QComboBox {background:#292a31;border:1px solid #404149;border-radius:6px;padding:5px;}
            QDialog#comparison QLabel {background:transparent;}
        """)
        self.models = (model_a, model_b)
        self.task = None
        self.result = None
        self.held = False
        self.view = CompareView()
        self.view.setMinimumSize(250, 140)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for mode, title in (
            ("a", "A"),
            ("b", "B"),
            ("overlay", tr("Überlagerung")),
            ("difference", tr("Differenz")),
        ):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.setCheckable(True)
            self.group.addButton(button)
            button.clicked.connect(self.display)
            self.buttons[mode] = button
            top.addWidget(button)
        self.buttons["overlay"].setChecked(True)
        top.addStretch()
        fit = QPushButton(tr("Einpassen"))
        fit.setAutoDefault(False)
        fit.clicked.connect(self.view.fit)
        top.addWidget(fit)
        names = QHBoxLayout()
        layout.addLayout(names)
        for key, name, color in (("A", name_a, "#52b8ff"), ("B", name_b, "#ff9e3d")):
            names.addWidget(label("● " + key, color))
            item = label(str(name))
            item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            item.setToolTip(str(name).replace("&", "&amp;").replace("<", "&lt;"))
            names.addWidget(item, 1)
        layout.addWidget(self.view, 1)
        options = QHBoxLayout()
        layout.addLayout(options)
        self.alignment = QComboBox()
        self.alignment.setAccessibleName(tr("Ausrichtung"))
        if all(getattr(model[1], "origin", None) is not None for model in self.models):
            self.alignment.addItem(tr("Originalposition"), True)
        self.alignment.addItem(tr("Mittig ausrichten"), False)
        self.alignment.setEnabled(self.alignment.count() > 1)
        self.alignment.currentIndexChanged.connect(self.align)
        options.addWidget(self.alignment)
        options.addStretch()
        options.addWidget(label(tr("Leertaste halten für A, loslassen für B")))
        self.message = label("")
        self.message.setWordWrap(True)
        self.message.setObjectName("caption")
        layout.addWidget(self.message)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)
        layout.addLayout(grid)
        self.values = []
        for row, title in enumerate(("mm", "X", "Y", "Z", tr("Volumen (mm³)"))):
            grid.addWidget(label(title), row, 0)
            cells = []
            for col, heading in enumerate(("A", "B", "Δ B − A"), 1):
                cell = label(heading if row == 0 else "—")
                cell.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                grid.addWidget(cell, row, col)
                cells.append(cell)
            if row:
                self.values.append(cells)
        legend = QHBoxLayout()
        layout.addLayout(legend)
        self.added = label("", "#3df095")
        self.removed = label("", "#ff4f57")
        legend.addWidget(self.added)
        legend.addWidget(self.removed)
        legend.addStretch()
        self.resize(900, 720)
        self.align()
        QApplication.instance().installEventFilter(self)

    def align(self):
        self.result = None
        self.buttons["overlay"].setChecked(True)
        self.view.mode = "overlay"
        self.view.meshes.clear()
        self.view.update()
        for cell in self.values[-1]:
            cell.setText("—")
        self.added.clear()
        self.removed.clear()
        self.start(overlay)

    def start(self, function):
        self.message.setText(tr("Vergleich wird berechnet …"))
        self.alignment.setEnabled(False)
        self.buttons["difference"].setEnabled(False)
        self.task = task = Calculation()
        task.finished.connect(self.ready)
        models = self.models
        original = self.alignment.currentData()
        QThreadPool.globalInstance().start(lambda: task.run(function, models, original))

    def ready(self, result, error):
        self.task = None
        self.alignment.setEnabled(self.alignment.count() > 1)
        if result is None:
            self.message.setText(tr(error))
            return
        reset = self.result is None
        self.result = result
        self.view.set_result(result, reset)
        for cells, a, b in zip(
            self.values, (*result.size_a, result.volume_a), (*result.size_b, result.volume_b)
        ):
            for cell, value in zip(cells, (a, b, None if a is None or b is None else b - a)):
                cell.setText(
                    "—"
                    if value is None
                    else number(value, "+.5g" if cell == cells[-1] and value else ".5g")
                )
        if result.added_volume is not None:
            self.added.setText(
                tr("● Hinzugefügt  {v} mm³").format(v=number(result.added_volume, ".5g"))
            )
            self.removed.setText(
                tr("● Entfernt  {v} mm³").format(v=number(result.removed_volume, ".5g"))
            )
        self.buttons["difference"].setEnabled(not error)
        if error:
            self.buttons["overlay"].setChecked(True)
        self.display()
        if error:
            self.message.setText(tr(error))

    def display(self):
        mode = next(key for key, button in self.buttons.items() if button.isChecked())
        if mode == "difference" and self.result.added_volume is None:
            self.start(compare)
            return
        self.view.mode = mode
        self.view.update()
        if self.task or self.result is None or self.result.error:
            return
        if mode == "difference" and not len(self.result.added) and not len(self.result.removed):
            self.message.setText(tr("Kein Volumenunterschied."))
        elif self.result.volume_a is None:
            self.message.setText(tr("„Differenz“ berechnet die Volumenänderungen."))
        else:
            self.message.setText(tr("Links drehen  ·  Rechts verschieben  ·  Rad zoomen"))

    def event(self, event):
        if event.type() == QEvent.WindowDeactivate and self.held:
            self.held = False
            self.buttons["b"].click()
        return super().event(event)

    def eventFilter(self, obj, event):
        if (
            event.type() in (QEvent.KeyPress, QEvent.KeyRelease)
            and event.key() == Qt.Key_Space
            and self.isActiveWindow()
        ):
            if event.type() == QEvent.KeyPress:
                self.keyPressEvent(event)
            else:
                self.keyReleaseEvent(event)
            return True
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            if not event.isAutoRepeat():
                self.held = True
                self.buttons["a"].click()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat() and self.held:
            self.held = False
            self.buttons["b"].click()
            return
        super().keyReleaseEvent(event)
