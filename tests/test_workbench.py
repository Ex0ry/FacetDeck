import tempfile
import time
from pathlib import Path
from unittest.mock import Mock, patch

import trimesh
from PySide6.QtCore import QSettings
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtWidgets import QApplication

from facetdeck import viewer
from facetdeck.models import load

app = QApplication([])
fmt = QSurfaceFormat()
fmt.setVersion(3, 3)
fmt.setProfile(QSurfaceFormat.CoreProfile)
fmt.setDepthBufferSize(24)
fmt.setSamples(4)
QSurfaceFormat.setDefaultFormat(fmt)


def wait():
    start = time.monotonic()
    while win.reader or win.panel.task:
        app.processEvents()
        time.sleep(0.01)
        assert time.monotonic() - start < 20
    app.processEvents()


def fail(*args):
    import traceback

    traceback.print_exception(*args)
    import os

    os._exit(3)


import sys

sys.excepthook = fail
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    viewer.SETTINGS = QSettings(str(folder / "test.ini"), QSettings.IniFormat)
    viewer.SETTINGS.setValue("language", "de")
    win = viewer.Window()
    win.show()
    original = trimesh.creation.box(extents=(18, 13, 16))
    joined = trimesh.util.concatenate([original, original.copy().apply_translation([24, 0, 0])])
    joined.export(folder / "Reference-01.stl")
    original.export(folder / "Bracket.stl")
    win.open(str(folder / "Reference-01.stl"))
    wait()
    panel = win.panel
    panel.material.split.click()
    wait()
    item = win.items[win.active]
    assert len(item["groups"]) == 2, item.get("notice", "")
    panel.material.visibility(solo=True)
    assert len(win.view.data) == 12
    panel.material.visibility(all_parts=True)
    assert len(win.view.data) == 24
    win.layers.click()
    assert win.view.layer_height == 0.2
    app.processEvents()
    layers = win.view.grabFramebuffer()
    win.shaded.click()
    app.processEvents()
    assert win.view.layer_height == 0
    assert win.view.grabFramebuffer() != layers
    win.layers.click()
    panel.height_input.setValue(0.12)
    assert win.view.layer_height == 0.12
    for name in ["PLA", "PETG", "Silk PLA", "Glass", "Steel"]:
        panel.material.finish.setCurrentText(name)
        app.processEvents()
        assert win.view.filament == name
        test = win.view.grabFramebuffer()
        assert not test.isNull()
    panel.material.finish.setCurrentText("PLA")
    panel.angle.setValue(60)
    panel.launch("check")
    wait()
    assert item["stats"]["angle"] == 60
    assert panel.shells.text() == "2" and panel.floating.text() == "0"
    panel.launch(("walls", 0.4))
    wait()
    assert item["stats"]["hits"] == 0 and win.view.issues is None
    assert panel.wall_result.isVisible()
    panel.section.setValue(60)
    assert win.view.section == 0.60
    panel.section.setValue(100)
    panel.gap = 3
    panel.launch("pack")
    wait()
    assert item.get("modified"), item.get("notice")
    assert len(item["groups"]) == 2
    panel.undo.click()
    panel.launch("orient")
    wait()
    assert "orientation" in item["stats"], item.get("notice")
    panel.undo.click()
    with patch("facetdeck.slicers.launch") as launch:
        panel.launch(("slicer", Path(tmp) / "Cura.exe"))
        wait()
        launch.assert_called_once()
        staged = launch.call_args.args[1]
        assert staged.exists() and len(load(staged)[0]) == 24
        staged.unlink()
    win.open(str(folder / "Bracket.stl"))
    wait()
    assert win.view.layer_height == 0.0
    assert panel.material.parts.isHidden()
    win.combine_tabs()
    wait()
    assert len(win.items[win.active]["groups"]) == 2
    assert not panel.material.parts.isHidden()
    win.tabs.setCurrentIndex(0)
    assert win.view.layer_height == 0.12
    # Verify both overlays and that switching tabs clears the active face mask.
    sheet = trimesh.creation.box(extents=(18, 13, 0.3))
    raised = sheet.copy().apply_translation([24, 0, 3])
    trimesh.util.concatenate([sheet, raised]).export(folder / "Sheets.stl")
    win.open(str(folder / "Sheets.stl"))
    wait()
    panel.launch("check")
    wait()
    assert panel.floating.text() == "1"
    panel.show_raised.click()
    assert win.view.issues.sum() == 12
    floating_frame = win.view.grabFramebuffer()
    panel.launch(("walls", 0.4))
    wait()
    assert panel.show_thin.isChecked() and not panel.show_raised.isChecked()
    assert win.view.issues.sum() == 8
    assert win.view.grabFramebuffer() != floating_frame
    win.tabs.setCurrentIndex(0)
    assert win.view.issues is None
    win.tabs.setCurrentIndex(win.tabs.count() - 1)
    assert win.view.issues.sum() == 8
    panel.show_thin.click()
    assert win.view.issues is None
    # A file reloaded after cache eviction may have a different triangle count.
    sheets = win.items[win.active]
    win.tabs.setCurrentIndex(0)
    sheets["model"] = (Mock(nbytes=513 * 1024**2),)
    original.export(folder / "Next.stl")
    win.open(str(folder / "Next.stl"))
    wait()
    assert "model" not in sheets and "stats" not in sheets
    print(
        "Print UI, slicer staging, layer modes, split, orientation, pack and combined tabs passed."
    )
    for item in win.items.values():
        item["modified"] = False
    win.close()
    app.processEvents()
