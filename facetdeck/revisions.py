"""Read a revision on the serial import queue without replacing a working preview."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from facetdeck.browse import file_stamp
from facetdeck.i18n import tr


@dataclass
class Revision:
    key: str
    item: dict
    path: str
    compare: bool
    before: tuple
    reader: object = None
    result: object = None
    error: str = ""


def _model(item):
    model = item["model"]
    if item.get("modified") or item.get("virtual") or item.get("sources"):
        # A transformed mesh no longer has a trusted export coordinate frame.
        import numpy as np

        return model[0], np.asarray(model[1]), model[2]
    return model


def _title(key, item):
    return item.get("title", Path(key).name)


class RevisionActions:
    def compare_tabs(self, key_a, key_b):
        a, b = self.items.get(key_a, {}), self.items.get(key_b, {})
        if "model" not in a or "model" not in b:
            return
        from facetdeck.compare import CompareDialog

        dialog = CompareDialog(self, _title(key_a, a), _model(a), _title(key_b, b), _model(b))
        dialog.exec()
        dialog.deleteLater()

    def compare_file(self, key):
        from facetdeck.viewer import PATTERNS

        item = self.items.get(key, {})
        if "model" not in item or self.revision:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Modelle vergleichen"),
            str(Path(key).parent),
            tr("3D-Modelle (") + PATTERNS,
        )
        if path and self.items.get(key) is item:
            self._read_revision(key, path, True)

    def reload_revision(self, compare=False):
        key = self.active
        item = self.items.get(key, {})
        if self.revision or "model" not in item or item.get("virtual"):
            return False
        if not compare and not self.discard(key):
            return False
        if self.items.get(key) is not item:
            return False
        self.folder.cache.pop(key, None)
        if self.folder.path:
            self.folder.rescan()
        return self._read_revision(key, key, compare)

    def _read_revision(self, key, path, compare):
        item = self.items[key]
        if self.revision or (self.panel.task and self.panel.task.item is item):
            return False
        self.revision = Revision(key, item, path, compare, item["model"])
        self.tabs.set_load_state(key, "waiting")
        self.start_next()
        return True

    def start_revision(self):
        from facetdeck.viewer import Reader

        job = self.revision
        source = {} if job.compare else {"sources": job.item.get("sources")}
        job.reader = self.reader = Reader(job.path, source, self.panel.bedsize.copy())
        self.tabs.set_load_state(job.key, "loading")
        self.reader.done.connect(self.loaded)
        self.reader.finished.connect(self.finished)
        self.reader.start()

    def finish_revision(self, reader):
        job, self.revision = self.revision, None
        item = job.item
        current = self.items.get(job.key) is item
        if current:
            self.tabs.set_load_state(job.key, None)
        if (
            not current
            or item.get("model") is not job.before
            or (self.panel.task and self.panel.task.item is item)
            or not self.isVisible()
        ):
            self.live.finished(False)
            return
        if reader.stamp:
            try:
                if file_stamp(job.path) != reader.stamp:
                    job.error = tr("Die Datei wurde während des Ladens geändert.")
            except OSError as exc:
                job.error = str(exc)
        if job.error or not job.result:
            self.live.finished(False)
            if job.key == self.active:
                self.notify(
                    tr("Laden fehlgeschlagen. Die bisherige Ansicht bleibt erhalten."),
                    job.error,
                )
            return

        model, _groups = job.result
        if job.compare:
            from facetdeck.compare import CompareDialog

            dialog = CompareDialog(
                self, _title(job.key, item), _model(item), Path(job.path).name, model
            )
            dialog.exec()
            dialog.deleteLater()
        else:
            # Drop derived results, undo and per-face state only after validation.
            keep = (
                "used",
                "title",
                "sources",
                "initial_view",
                "camera",
                "mode",
                "height",
                "filament",
                "tint",
                "gloss",
                "angle",
                "section",
            )
            self.items[job.key] = {k: item[k] for k in keep if k in item}
            self.items[job.key]["stamp"] = reader.stamp
            self.loaded(job.key, job.result, "")
        self.live.finished(True)
        self.live.sync()
