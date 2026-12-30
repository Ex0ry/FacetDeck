"""Tab context actions and a bounded history of import recipes."""

from collections import deque
from pathlib import Path

from PySide6.QtCore import QPointF, QProcess, Qt
from PySide6.QtGui import QQuaternion
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QTabBar

from facetdeck.i18n import tr


class TabActions:
    def __init__(self, owner):
        self.owner = owner
        self.tabs = owner.tabs
        self.pins = set()
        self.history = deque(maxlen=10)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.context_menu)
        owner.shortcuts.add("Ctrl+Shift+T", self.reopen, "Geschlossenen Tab wieder öffnen")
        owner.shortcuts.add("Ctrl+E", self.reveal, "Im Explorer anzeigen")
        owner.shortcuts.add("Ctrl+Shift+C", self.copy_path, "Dateipfad kopieren")

    def pinned(self, path):
        return path in self.pins

    def toggle_pin(self, path):
        if path not in self.owner.items:
            return
        self.pins.symmetric_difference_update([path])
        index = self.owner.tab_index(path)
        button = self.tabs.tabButton(index, QTabBar.RightSide)
        button.pinned = self.pinned(path)
        button.setEnabled(not button.pinned)
        button.localize()
        self.tabs.update(self.tabs.tabRect(index))

    def closed(self, path, item):
        self.pins.discard(path)
        if item.get("virtual"):
            return
        # Keep only enough information to reload the sources, never meshes or undo data.
        recipe = {
            k: item[k]
            for k in ("sources", "title", "initial_view", "camera", "mode")
            if k in item
        }
        if self.owner.active == path and self.owner.view.data is not None:
            view = self.owner.view
            recipe["camera"] = (QQuaternion(view.rot), view.zoom, QPointF(view.pan), view.wire)
        self.history.append((path, recipe))

    def reopen(self):
        if not self.history:
            return
        path, recipe = self.history.pop()
        existing = next((p for p in self.owner.items if p.casefold() == path.casefold()), None)
        if existing:
            self.tabs.setCurrentIndex(self.owner.tab_index(existing))
        else:
            self.owner.add_file_tab(path, recipe)

    def is_file(self, path):
        item = self.owner.items.get(path)
        return item is not None and not item.get("virtual") and not item.get("sources")

    def reveal(self, path=None):
        path = path or self.owner.active
        if not self.is_file(path):
            return
        started, _ = QProcess.startDetached("explorer.exe", ["/select,", path])
        if not started:
            QMessageBox.warning(
                self.owner, "FacetDeck", tr("Datei konnte im Explorer nicht angezeigt werden.")
            )

    def copy_path(self, path=None):
        path = path or self.owner.active
        if self.is_file(path):
            QApplication.clipboard().setText(path)

    def close(self, path):
        if path in self.owner.items and not self.pinned(path):
            self.owner.close_tab(self.owner.tab_index(path))

    def close_others(self, path):
        # A discard prompt can process other window events. Resolve each index afresh.
        for other in reversed(list(self.owner.items)):
            if path not in self.owner.items:
                break
            if other != path and other in self.owner.items and not self.pinned(other):
                self.close(other)
                if other in self.owner.items:
                    break

    def menu(self, path):
        menu = QMenu(self.tabs)
        pinned = self.pinned(path)
        menu.addAction(
            tr("Tab lösen") if pinned else tr("Tab anheften"), lambda: self.toggle_pin(path)
        )
        compare = menu.addMenu(tr("Vergleichen mit…"))
        compare.setEnabled("model" in self.owner.items[path])
        compare.addAction(tr("Datei auswählen…"), lambda: self.owner.compare_file(path))
        compare.addSeparator()
        for other, item in self.owner.items.items():
            if other != path and "model" in item:
                title = item.get("title", Path(other).name).replace("&", "&&")
                action = compare.addAction(
                    title,
                    lambda checked=False, target=other: self.owner.compare_tabs(path, target),
                )
                action.setToolTip(self.tabs.tabToolTip(self.owner.tab_index(other)))
        compare.setToolTipsVisible(True)

        def command(label, key, callback):
            shortcut = self.owner.shortcuts.text(key)
            return menu.addAction((tr(label) + "\t" + shortcut).rstrip(), callback)

        menu.addSeparator()
        command("Im Explorer anzeigen", "Ctrl+E", lambda: self.reveal(path)).setEnabled(
            self.is_file(path)
        )
        command("Dateipfad kopieren", "Ctrl+Shift+C", lambda: self.copy_path(path)).setEnabled(
            self.is_file(path)
        )
        menu.addSeparator()
        command("Tab schließen", "Ctrl+W", lambda: self.close(path)).setEnabled(not pinned)
        menu.addAction(tr("Andere Tabs schließen"), lambda: self.close_others(path)).setEnabled(
            any(other != path and not self.pinned(other) for other in self.owner.items)
        )
        command("Geschlossenen Tab wieder öffnen", "Ctrl+Shift+T", self.reopen).setEnabled(
            bool(self.history)
        )
        return menu

    def context_menu(self, pos):
        index = self.tabs.tabAt(pos)
        if index < 0:
            return
        menu = self.menu(self.tabs.tabData(index))
        menu.exec(self.tabs.mapToGlobal(pos))
        menu.deleteLater()
