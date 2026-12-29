"""Use a real OpenGL viewport and an isolated slicer cache for fit-test interaction."""

import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import trimesh
from PySide6.QtCore import QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facetdeck import viewer
from facetdeck.fit_dialog import FitDialog


def capture(widget, name):
    if path := os.environ.get("FACETDECK_TEST_IMAGES"):
        assert widget.grab().save(str(Path(path) / (name + ".png")))


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        viewer.SETTINGS = QSettings(str(folder / "test.ini"), QSettings.IniFormat)
        viewer.SETTINGS.setValue("language", "de")
        window = viewer.Window()
        window.show()
        panel = window.panel

        def wait():
            end = time.monotonic() + 45
            while panel.task or window.reader:
                QTest.qWait(10)
                assert time.monotonic() < end
            app.processEvents()

        src = folder / "Buchse.stl"
        trimesh.creation.annulus(r_min=4, r_max=20, height=8, sections=64).export(src)
        original = src.read_bytes()
        window.open(str(src))
        wait()
        item = window.items[window.active]
        data = item["model"][0]
        panel.page(2)
        app.processEvents()
        capture(window, "tools")
        errors = []

        def draw():
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, FitDialog)
                v = dialog.view
                assert not v.grabFramebuffer().isNull()
                for plane, button in zip(("Oben", "Vorne", "Rechts"), dialog.planes.buttons()):
                    button.click()
                    assert v.plane == plane
                    assert dialog.far.value() == (8 if plane == "Oben" else 40)
                dialog.planes.buttons()[0].click()
                v.magnify(1.05)
                v.pan += QPointF(13, -9)
                rot = v.rot
                a = (v.origin() + QPointF(10, -8) * v.scale_mm()).toPoint()
                b = (v.origin() + QPointF(-10, 8) * v.scale_mm()).toPoint()
                QTest.mousePress(v, Qt.LeftButton, pos=a)
                QTest.mouseMove(v, b)
                QTest.mouseRelease(v, Qt.LeftButton, pos=b)
                assert v.rot == rot and abs(v.crop.width() - 20) < 0.15
                assert abs(v.crop.height() - 16) < 0.15
                dialog.far.setValue(4)
                dialog.near.setValue(5)
                assert not dialog.create.isEnabled()
                dialog.near.setValue(0)
                dialog.values[0][1].setValue(0.2)
                assert not dialog.create.isEnabled()
                dialog.values[0][1].setValue(0.1)
                assert dialog.create.isEnabled()
                app.processEvents()
                frame = v.grab().toImage()
                edge = v.origin() + QPointF(0, -v.crop.bottom()) * v.scale_mm()
                pixel = (edge * frame.devicePixelRatio()).toPoint()
                color = frame.pixelColor(pixel)
                assert color.red() > color.blue() + 60, color.name()
                capture(dialog, "selection")
                dialog.resize(800, 490)
                app.processEvents()
                assert dialog.height() <= 490
                assert (
                    dialog.create.visibleRegion().boundingRect().height()
                    == dialog.create.height()
                )
                dialog.create.click()
            except Exception as exc:  # noqa: BLE001 - re-raise outside the modal event loop
                errors.append(exc)
                if dialog:
                    dialog.reject()

        QTimer.singleShot(150, draw)
        panel.samples.click()
        if errors:
            raise errors[0]
        wait()
        assert window.tabs.count() == 2, item.get("notice")
        plate = window.items[window.active]
        assert plate["virtual"] and len(plate["groups"]) == 3
        assert not item.get("modified") and item["model"][0] is data
        assert panel.send.isEnabled() and window.view.data is plate["model"][0]
        panel.check.click()
        wait()
        assert plate["stats"]["sealed"]
        capture(window, "samples")
        window.updates._show("FacetDeck {version} ist verfügbar.", "v1.2.3")
        app.processEvents()
        capture(window, "notification")
        window.change_language("en")
        assert window.updates.label.text() == "FacetDeck v1.2.3 is available."
        window.updates.close.click()
        with (
            patch("facetdeck.inspector.QStandardPaths.writableLocation", return_value=tmp),
            patch("facetdeck.slicers.launch") as launch,
        ):
            panel.launch(("slicer", folder / "Cura.exe"))
            wait()
            launch.assert_called_once()
            staged = launch.call_args.args[1]
            assert staged.is_relative_to(folder)
            printed = trimesh.load_mesh(staged)
            assert printed.is_volume and len(printed.split()) == 3
            assert abs(printed.extents[2] - 4) < 1e-4
        window.tabs.setCurrentIndex(0)
        assert window.view.data is data and src.read_bytes() == original
        plate["modified"] = False
        window.close()
        app.processEvents()
    print(
        "Rectangle selection, validation, plate preview, staged STL and source isolation passed."
    )


if __name__ == "__main__":
    main()
