"""Folder navigation and bounded read-ahead, independent of the visible tabs."""

import os
import re
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QThreadPool, QTimer, Signal

MIB = 1024**2
MAX_CACHE = 96 * MIB


def file_stamp(path):
    stat = os.stat(path)
    return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _natural(name):
    # Numeric order for revisions such as Part 2, Part 9, Part 10.
    return [
        int(s) if i % 2 else s for i, s in enumerate(re.split(r"([0-9]+)", name.casefold()))
    ]


def _index(directory, extensions):
    try:
        with os.scandir(directory) as entries:
            names = [
                e.name
                for e in entries
                if e.name.rpartition(".")[2].lower() in extensions
                and "." in e.name
                and e.is_file()
            ]
        paths = [os.path.join(directory, name) for name in sorted(names, key=_natural)]
        return paths, {os.path.normcase(p): i for i, p in enumerate(paths)}
    except OSError:
        return [], {}


def _local(path):
    if os.name != "nt":
        return True
    import ctypes

    drive = Path(path).anchor
    return not drive.startswith("\\\\") and ctypes.windll.kernel32.GetDriveTypeW(drive) == 3


def _read_ahead(path, capacity):
    """Prepare small binary STLs. Warm other formats without running CAD importers."""
    try:
        if not _local(path):
            return None
        info = os.stat(path, follow_symlinks=False)
        # Avoid links, offline files and cloud placeholders requiring a download.
        attributes = getattr(info, "st_file_attributes", 0)
        if attributes & (0x1000 | 0x40000 | 0x400000):
            return None
        # Hydrated cloud files can also be reparse points. Allow only the cloud tag family.
        if attributes & 0x400 and getattr(info, "st_reparse_tag", 0) & 0xFFFF0FFF != 0x9000001A:
            return None
        stamp = file_stamp(path)
        if path.lower().endswith(".stl") and stamp[0] <= min(32 * MIB, capacity * 50 // 72):
            from facetdeck.models import binary_stl, prepare

            triangles = binary_stl(Path(path))
            if triangles is not None:
                model = prepare(triangles, "stl")
                if stamp == file_stamp(path):
                    return stamp, (model, [(Path(path).stem, 0, len(triangles))])
                return None
        # A small sequential read keeps heavier formats off the geometry queue.
        from facetdeck.models import shared_read

        with shared_read(path) as stream:
            for _ in range(8):
                if not stream.read(MIB):
                    break
    except (OSError, ValueError, MemoryError):
        pass
    return None


class Folder(QObject):
    changed = Signal()
    navigate = Signal(str)
    indexed = Signal(int, object)
    prepared = Signal(int, str, object)

    def __init__(self, owner, extensions):
        super().__init__(owner)
        self.extensions = frozenset(extensions)
        self.path = self.directory = None
        self.files = []
        self.positions = {}
        self.position = -1
        self.scanning = False
        self.steps = 0
        self.generation = 0
        self.cache = {}
        self.capacity = MAX_CACHE
        self.attempted = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.rescan)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.prefetch)
        self.indexed.connect(self._indexed)
        self.prepared.connect(self._prepared)

    def set_path(self, path):
        directory = os.path.dirname(path) if path else None
        if directory != self.directory:
            self.directory = directory
            self.files = []
            self.positions = {}
            self.cache.clear()
            self.steps = 0
            if old := self.watcher.directories():
                self.watcher.removePaths(old)
            self.path = path
            self.rescan()
            if self.scanning:
                self._select()
        elif path != self.path:
            self.path = path
            self.steps = 0
            self._select()

    def rescan(self, *_):
        self.generation += 1
        self.pool.clear()
        self.delay.stop()
        self.attempted.clear()
        self.scanning = bool(self.directory)
        if not self.directory:
            self._select()
            return
        directory, generation = self.directory, self.generation
        self.pool.start(
            lambda: self.indexed.emit(generation, _index(directory, self.extensions))
        )

    def _indexed(self, generation, index):
        if generation != self.generation:
            return
        self.scanning = False
        self.files, self.positions = index
        if not self.watcher.directories() and _local(self.directory):
            self.watcher.addPath(self.directory)
        self._select()
        if self.steps:
            steps, self.steps = self.steps, 0
            self.move(steps)

    def _select(self):
        self.position = self.positions.get(os.path.normcase(self.path or ""), -1)
        neighbors = self.neighbors()
        self.cache = {p: m for p, m in self.cache.items() if p in neighbors or p == self.path}
        self.attempted.intersection_update(neighbors)
        self.changed.emit()
        self.schedule()

    def move(self, step):
        if not self.path:
            return
        if self.scanning:
            self.steps += step
        elif self.position >= 0:
            index = max(0, min(len(self.files) - 1, self.position + step))
            if index != self.position:
                self.navigate.emit(self.files[index])

    def neighbors(self):
        if self.position < 0:
            return []
        return [
            self.files[i]
            for i in (self.position + 1, self.position - 1)
            if 0 <= i < len(self.files)
        ]

    def schedule(self):
        if self.path and not self.scanning:
            self.delay.start(300)

    def prefetch(self):
        owner = self.parent()
        if self.scanning or not owner.isVisible():
            return
        if owner.reader or owner.panel.task or owner.external_timer.isActive():
            self.schedule()
            return
        for path in self.neighbors():
            if path in owner.items or path in self.cache or path in self.attempted:
                continue
            self.attempted.add(path)
            self.pool.start(
                lambda p=path, g=self.generation, cap=self.capacity: self.prepared.emit(
                    g, p, _read_ahead(p, cap)
                )
            )
            return

    def _prepared(self, generation, path, result):
        if generation == self.generation and path in self.neighbors():
            if result and path not in self.parent().items:
                self.store(path, result)
            self.schedule()

    def store(self, path, result):
        if result[1][0][0].nbytes <= self.capacity:
            self.cache[path] = result
            self.trim(self.capacity)

    def trim(self, available):
        self.capacity = max(0, min(MAX_CACHE, available))
        while (
            self.cache
            and sum(entry[1][0][0].nbytes for entry in self.cache.values()) > self.capacity
        ):
            self.cache.pop(next(iter(self.cache)))
