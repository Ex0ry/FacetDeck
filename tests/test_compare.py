"""Exercise the shared camera, physical dimensions and solid fallback on a GL desktop."""

import os
import time
from pathlib import Path

import numpy as np
import trimesh
from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facetdeck.compare import CompareDialog
from facetdeck.models import prepare


def wait(dialog):
    deadline = time.monotonic() + 10
    while dialog.task:
        assert time.monotonic() < deadline
        QTest.qWait(10)
    QTest.qWait(40)


def frame(dialog, name):
    image = dialog.view.grabFramebuffer()
    assert not image.isNull()
    if folder := os.environ.get("FACETDECK_TEST_IMAGES"):
        assert dialog.grab().save(str(Path(folder) / f"compare-{name}.png"))
    return np.frombuffer(image.bits(), dtype="u1").copy().reshape(-1, 4)


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    app.setStyleSheet(
        (Path(__file__).parents[1] / "facetdeck/assets/theme.qss").read_text(encoding="utf-8")
    )
    box = trimesh.creation.box(extents=(20, 10, 10))
    a = prepare(box.triangles, ".stl")
    b = prepare(trimesh.creation.box(extents=(10, 20, 10)).triangles, ".stl")
    dialog = CompareDialog(None, "Gehäuse A.stl", a, "Gehäuse B.stl", b)
    dialog.show()
    wait(dialog)
    assert dialog.result is not None, dialog.message.text()
    assert dialog.values[0][2].text() == "-10"
    overlay = frame(dialog, "overlay")
    dialog.view.magnify(1.07)
    camera = dialog.view.rot, dialog.view.zoom, dialog.view.pan
    QTest.keyPress(dialog.buttons["overlay"], Qt.Key_Space)
    assert dialog.view.mode == "a"
    first = frame(dialog, "a")
    QTest.keyRelease(dialog.buttons["overlay"], Qt.Key_Space)
    assert dialog.view.mode == "b"
    second = frame(dialog, "b")
    assert not np.array_equal(first, second)
    assert np.ptp(overlay[:, 1]) > 60
    dialog.buttons["difference"].click()
    wait(dialog)
    assert dialog.view.mode == "difference", dialog.message.text()
    np.testing.assert_allclose([dialog.result.added_volume, dialog.result.removed_volume], 1000)
    assert (dialog.view.rot, dialog.view.zoom, dialog.view.pan) == camera
    dialog.resize(560, 530)
    QTest.qWait(60)
    pixels = frame(dialog, "difference")
    _blue, green, red = pixels[:, :3].astype(int).T
    assert (green > red + 50).sum() > 200
    assert (red > green + 50).sum() > 200
    dialog.alignment.setCurrentIndex(1)
    wait(dialog)
    assert dialog.result.added_volume is None and not dialog.added.text()
    assert dialog.view.mode == "overlay"
    dialog.close()
    opened = prepare(box.triangles[:-1], ".stl")
    fallback = CompareDialog(None, "A", opened, "B", b)
    fallback.show()
    wait(fallback)
    fallback.buttons["difference"].click()
    wait(fallback)
    assert fallback.view.mode == "overlay" and fallback.result.error
    assert not fallback.buttons["difference"].isEnabled()
    frame(fallback, "open")
    fallback.close()
    # A modal comparison may close before the worker hands its meshes to Qt.
    closing = CompareDialog(None, "A", a, "B", b)
    QTimer.singleShot(0, closing.reject)
    assert closing.exec() == 0
    closing.deleteLater()
    QTest.qWait(20)
    assert QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()
    print(
        "Comparison camera, colors, space switching, deltas and open surface fallback passed."
    )


if __name__ == "__main__":
    main()
