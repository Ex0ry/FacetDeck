"""Compact file tabs with a consistent close target at all Windows scales."""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QLabel,
    QPushButton,
    QTabBar,
    QVBoxLayout,
)

from facetdeck.i18n import tr


def _layout_icon(shared):
    image = QPixmap(96, 64)
    image.setDevicePixelRatio(2)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor("#9297a3"), 1.4))
    for x in [2] if shared else [2, 26]:
        width = 44 if shared else 20
        painter.drawRoundedRect(QRectF(x, 4, width, 24), 3, 3)
        painter.drawLine(x, 10, x + width, 10)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#ffb581"))
    painter.drawRoundedRect(QRectF(11 if shared else 7, 14, 10, 10), 2, 2)
    painter.drawEllipse(QRectF(27 if shared else 31, 14, 10, 10))
    painter.end()
    return QIcon(image)


def choose_layout(parent, count):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Modelle öffnen"))
    dialog.setStyleSheet("""
        QDialog, QLabel {background:#1d1e23;}
        QLabel {font:600 12pt 'Segoe UI';padding-bottom:6px;}
        QPushButton[choice="true"] {background:#292a31;border:1px solid #404149;
            text-align:left;padding:10px 16px;font-weight:600;color:#f4f4f8;}
        QPushButton[choice="true"]:hover, QPushButton[choice="true"]:focus {
            background:#3e302a;border:1px solid #ffb581;color:#ffc59e;}
    """)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(22, 20, 22, 14)
    layout.setSpacing(10)
    layout.addWidget(QLabel(tr("Wie möchtest du {count} Dateien öffnen?").format(count=count)))
    for mode, title in (
        (1, tr("Alle auf einer neuen Platte")),
        (2, tr("Ein Tab pro Datei")),
    ):
        button = QPushButton(_layout_icon(mode == 1), title)
        button.setIconSize(QSize(56, 32))
        button.setProperty("choice", True)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda checked=False, result=mode: dialog.done(result))
        layout.addWidget(button)
    cancel = QPushButton(tr("Abbrechen"))
    cancel.clicked.connect(dialog.reject)
    layout.addWidget(cancel, 0, Qt.AlignRight)
    dialog.setFixedSize(dialog.sizeHint())
    result = dialog.exec()
    dialog.deleteLater()
    return {1: "plate", 2: "tabs"}.get(result)


class Close(QAbstractButton):
    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.pinned = False
        self.setFixedSize(24, 24)
        self.localize()
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self.request)

    def localize(self):
        if self.pinned:
            self.setAccessibleName(tr("Tab lösen"))
            self.setToolTip(tr("Tab lösen"))
            return
        self.setAccessibleName(tr("Tab schließen"))
        keys = getattr(self.window(), "shortcuts", None)
        shortcut = keys.text("Ctrl+W") if keys else ""
        self.setToolTip((tr("Tab schließen") + "    " + shortcut).rstrip())

    def request(self):
        for i in range(self.bar.count()):
            if self.bar.tabButton(i, QTabBar.RightSide) is self:
                self.bar.tabCloseRequested.emit(i)
                return

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.pinned:
            p.setPen(QPen(QColor("#ffb581"), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.translate(12, 12)
            p.rotate(35)
            p.drawLine(-4, -7, 4, -7)
            p.drawLine(-3, -7, -3, -2)
            p.drawLine(3, -7, 3, -2)
            p.drawLine(-3, -2, -5, 1)
            p.drawLine(3, -2, 5, 1)
            p.drawLine(-5, 1, 5, 1)
            p.drawLine(0, 1, 0, 7)
            return
        if self.underMouse():
            p.setBrush(QColor("#47484e"))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(self.rect(), 6, 6)
        p.setPen(
            QPen(
                QColor("#ffffff" if self.underMouse() else "#a5a6af"),
                1.35,
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )
        p.drawLine(8, 8, 16, 16)
        p.drawLine(16, 8, 8, 16)


class ModelTabs(QTabBar):
    def __init__(self):
        super().__init__()
        self._load_states = {}
        self.setDrawBase(False)
        self.setUsesScrollButtons(True)
        self.setMouseTracking(True)
        self.setMovable(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            "QTabBar::tab {padding: 0 10px; margin:0; border:0;} QToolButton{background:#1d1e23; border:0;} QToolButton:hover{background:#34353b;}"
        )

    def set_load_state(self, path, state):
        if self._load_states.get(path) == state:
            return
        if state is None:
            self._load_states.pop(path)
        else:
            self._load_states[path] = state
        for i in range(self.count()):
            if self.tabData(i) == path:
                self.update(self.tabRect(i))
                break

    def tabInserted(self, i):
        super().tabInserted(i)
        self.setTabButton(i, QTabBar.RightSide, Close(self))

    def tabSizeHint(self, i):
        return QSize(
            min(
                250,
                max(
                    168,
                    self.fontMetrics().horizontalAdvance(Path(self.tabText(i)).stem) + 114,
                ),
            ),
            47,
        )

    def minimumTabSizeHint(self, i):
        return self.tabSizeHint(i)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            index = self.tabAt(event.position().toPoint())
            if index >= 0:
                self.tabCloseRequested.emit(index)
            return
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#1d1e23"))
        mouse = self.mapFromGlobal(self.cursor().pos())
        for i in range(self.count()):
            r = self.tabRect(i)
            if not r.intersects(event.rect()):
                continue
            active = i == self.currentIndex()
            box = QRectF(r).adjusted(6, 5, -2, -5)
            if active or r.contains(mouse):
                p.setBrush(QColor("#33343b" if active else "#26272d"))
                p.setPen(QPen(QColor("#424349" if active else "#2a2b31"), 1))
                p.drawRoundedRect(box, 8, 8)
            else:
                p.setPen(QColor("#36373c"))
                p.drawLine(r.right(), 14, r.right(), 32)
            name = Path(self.tabText(i).replace("&&", "&"))
            tag = name.suffix[1:].upper()
            font = QFont("Segoe UI", 8, QFont.DemiBold)
            p.setFont(font)
            width = p.fontMetrics().horizontalAdvance(tag) + 12
            badge = QRectF(box.left() + 11, box.center().y() - 10, width, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#523b30" if active else "#303138"))
            p.drawRoundedRect(badge, 4, 4)
            state = self._load_states.get(self.tabData(i))
            if state == "waiting":
                p.setBrush(QColor("#b8b9c3"))
                for offset in (-5, 0, 5):
                    p.drawEllipse(badge.center() + QPointF(offset, 0), 1.4, 1.4)
            elif state == "loading":
                p.setPen(QPen(QColor("#ffb581"), 2, Qt.SolidLine, Qt.RoundCap))
                ring = QRectF(0, 0, 10, 10)
                ring.moveCenter(badge.center())
                p.drawArc(ring, 0, 270 * 16)
            elif state == "error":
                p.setPen(QPen(QColor("#ff9898"), 2, Qt.SolidLine, Qt.RoundCap))
                center = badge.center()
                p.drawLine(center - QPointF(0, 5), center + QPointF(0, 1))
                p.drawPoint(center + QPointF(0, 5))
            else:
                p.setPen(QColor("#ffc299" if active else "#b8b9c3"))
                p.drawText(badge, Qt.AlignCenter, tag)
            p.setFont(QFont("Segoe UI", 10, QFont.DemiBold if active else QFont.Normal))
            p.setPen(QColor("#fafafc" if active else "#b9bbc4"))
            text = box.adjusted(width + 20, 0, -38, 0)
            p.drawText(
                text,
                Qt.AlignVCenter | Qt.AlignLeft,
                p.fontMetrics().elidedText(name.stem, Qt.ElideMiddle, int(text.width())),
            )
        p.end()
