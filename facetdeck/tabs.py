"""Compact file tabs with a consistent close target at all Windows scales."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QTabBar

from facetdeck.i18n import tr


class Close(QAbstractButton):
    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.setFixedSize(24, 24)
        self.localize()
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self.request)

    def localize(self):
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
        self.setDrawBase(False)
        self.setUsesScrollButtons(True)
        self.setMouseTracking(True)
        self.setMovable(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            "QTabBar::tab {padding: 0 10px; margin:0; border:0;} QToolButton{background:#1d1e23; border:0;} QToolButton:hover{background:#34353b;}"
        )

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
