"""Integrated reload, model-only mode, picking and multi-part section controls."""

import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import trimesh
from PySide6.QtCore import QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facetdeck import viewer
from facetdeck.compare import CompareDialog
from facetdeck.models import shared_read
from facetdeck.place import lay_face


def wait_for(predicate):
    end = time.monotonic() + 15
    while not predicate():
        QTest.qWait(15)
        assert time.monotonic() < end, "Viewer timed out"
    QApplication.processEvents()


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        viewer.SETTINGS = QSettings(str(root / "test.ini"), QSettings.IniFormat)
        viewer.SETTINGS.setValue("language", "de")
        files = root / "models"
        files.mkdir()
        path = files / "Gehäuse.stl"

        def export(width):
            part = trimesh.creation.box(extents=[width, 12, 8])
            part.apply_translation([width / 2, 0, 4])
            # CAD software commonly writes to an unrecognized staging name.
            staged = files / "export.tmp"
            staged.write_bytes(part.export(file_type="stl"))
            staged.replace(path)

        def capture(name):
            QTest.qWait(100)
            if dest := os.environ.get("FACETDECK_TEST_IMAGES"):
                assert win.grab().save(str(Path(dest) / (name + ".png")))

        def settled():
            return not win.reader and not win.panel.task and not win.jobs and not win.revision

        def loaded_width(width):
            return settled() and win.items[win.active]["model"][1][0] == width

        win = viewer.Window()
        win.resize(1160, 800)
        win.show()
        win.activateWindow()
        assert QTest.qWaitForWindowActive(win)
        export(24)
        win.open(str(path))
        wait_for(settled)
        assert win.items[win.active]["model"][1].origin == (12, 0, 4)
        win.view.setFocus()
        QTest.keyClick(win.view, Qt.Key_Tab)
        assert win.focus_mode and not win.header.isVisible() and not win.panel.isVisible()
        QTest.keyClick(win.view, Qt.Key_Escape)
        assert not win.focus_mode and win.header.isVisible() and win.panel.isVisible()
        win.orient("Rechts")
        win.zoom(1.13)
        win.view.pan += QPointF(7, -4)
        pose = win.view.rot, win.view.zoom, QPointF(win.view.pan)
        with patch.object(QApplication, "clipboard") as cb:
            QTest.mouseClick(win.panel.axes[0], Qt.LeftButton)
            cb.return_value.setText.assert_called_with("24")
            QTest.mouseClick(win.info, Qt.LeftButton)
            cb.return_value.setText.assert_called_with("24 × 12 × 8")
        with shared_read(path) as previous:
            path.rename(files / "previous.bak")
            export(30)
            assert previous.read() != path.read_bytes()
        wait_for(win.live.banner.isVisible)
        capture("live")
        seen = []

        def observe():
            dialog = app.activeModalWidget()
            if isinstance(dialog, CompareDialog):
                if dialog.task is None:
                    seen.append(tuple(m[1][0] for m in dialog.models))
                    dialog.reject()
                elif time.monotonic() < deadline:
                    QTimer.singleShot(20, observe)
                else:
                    dialog.reject()
            elif time.monotonic() < deadline:
                QTimer.singleShot(20, observe)

        deadline = time.monotonic() + 10
        QTimer.singleShot(10, observe)
        win.live.compare.click()
        wait_for(lambda: seen and settled())
        assert seen == [(24, 30)] and loaded_width(24)
        wait_for(win.live.banner.isVisible)
        win.live.reload.click()
        wait_for(lambda: loaded_width(30))
        assert (win.view.rot, win.view.zoom, win.view.pan) == pose
        win.live.automatic = True
        export(32)
        wait_for(lambda: loaded_width(32))
        old = win.view.data
        path.write_bytes(b"partial binary file")
        wait_for(lambda: settled() and win.live.banner.isVisible())
        assert win.view.data is old
        win.live.ignore.click()
        export(36)
        wait_for(lambda: loaded_width(36))
        win.panel.edit_tab.click()
        win.orient("Rechts")
        win.panel.lay.click()
        assert win.view.picking_surface
        capture("place")
        QTest.mouseClick(win.view, Qt.LeftButton, pos=win.view.rect().center())
        wait_for(settled)
        assert not win.view.picking_surface
        item = win.items[win.active]
        assert item["modified"] and item["history"]
        assert np.isclose(item["model"][1][2], 36)
        export(42)
        wait_for(win.live.banner.isVisible)
        assert item["modified"] and item["model"][1][2] == 36
        win.live.ignore.click()
        win.view.setFocus()
        QTest.keyClick(win.view, Qt.Key_Z, Qt.ControlModifier)
        assert not item["modified"] and loaded_width(36)
        win.live.automatic = False
        names = []
        for i in range(6):
            target = files / f"Ring {i}.stl"
            mesh = trimesh.creation.annulus(
                r_min=6 + i, r_max=13 + i, height=6 + 3 * i, sections=64
            )
            mesh.export(target)
            names.append(str(target))
        with patch("facetdeck.tabs.choose_layout", return_value="plate"):
            win.open_paths(names)
        wait_for(settled)
        win.orient("Iso")
        win.layers.click()
        panel = win.panel
        assert win.view.layer_height == 0.2 and panel.layer_number.maximum() == 105
        panel.layer_number.setValue(49)
        panel.layer_up.click()
        assert panel.layer_number.value() == 50 and np.isclose(win.view.section * 21, 10)
        capture("plate-section")
        panel.z_value.setValue(4.375)
        assert np.isclose(win.view.section * 21, 4.375)
        panel.section.setValue(100)
        assert win.view.section == 1
        capture("plate-layers")
        # A shared plate source is protected even when the PNG dialog returns it.
        original = Path(names[0]).read_bytes()
        with (
            patch.object(viewer.QFileDialog, "getSaveFileName", return_value=(names[0], "")),
            patch.object(viewer.QMessageBox, "warning") as warn,
        ):
            win.save()
            warn.assert_called_once()
        assert Path(names[0]).read_bytes() == original
        win.shaded.click()
        panel.edit_tab.click()
        panel.align_parts.click()
        assert win.view.part_ranges and panel.material.identify.isChecked()
        capture("plate-align")
        panel.print_tab.click()
        assert not win.view.part_ranges
        # A visible face belongs to one source part. Preserve all other part ranges.
        plate = win.items[win.active]
        data = plate["model"][0]
        first_stop = plate["groups"][0][2]
        side = np.flatnonzero(data[:first_stop, 0, 3] > 0.95)[0]
        placed, groups, _ = lay_face(plate, side)
        assert groups == plate["groups"]
        old_deltas = np.diff(data[first_stop:, 0, :3], axis=0) * plate["model"][1].max()
        new_deltas = np.diff(placed[0][first_stop:, 0, :3], axis=0) * placed[1].max()
        np.testing.assert_allclose(new_deltas, old_deltas, atol=2e-5)
        assert not win.view.grabFramebuffer().isNull()
        win.close()
        app.processEvents()
    print(
        "Live reload, revision comparison, focus, clipboard, face placement, undo and plate layers passed."
    )


if __name__ == "__main__":
    main()
