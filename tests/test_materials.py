"""Exercise material and selection state without OpenGL or native system dialogs."""

import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import numpy as np
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QPushButton

from facetdeck import i18n
from facetdeck.materials import DEFAULT, FINISHES, Materials


def main():
    app = QApplication([])
    data = np.zeros((2, 3, 6), dtype="f4")
    data[:, :, 0:3] = [[[0, 0, 0], [1, 0, 0], [0, 1, 1]], [[2, 2, 2], [3, 2, 2], [2, 3, 3]]]
    original = data.copy()
    model = (data, np.array([3, 3, 3]), "stl")
    owner = SimpleNamespace(
        view=Mock(),
        items={
            "one": {"model": model},
            "two": {
                "model": model,
                "source_model": model,
                "groups": [("Bolt", 0, 1), ("Nut", 1, 2)],
            },
        },
        active="one",
        split_parts=Mock(),
        apply_parts=Mock(),
    )
    panel = Materials(owner)
    panel.setFixedWidth(286)
    panel.refresh()
    panel.show()
    app.processEvents()
    assert panel.parts.isHidden() and panel.alignment.isHidden() and panel.split.isVisible()
    panel.split.click()
    owner.split_parts.assert_called_once_with()
    for finish in FINISHES:
        panel.finish.setCurrentText(finish)
        assert owner.items["one"].get("filament", "PLA") == finish
        assert owner.view.filament == finish
    with patch("facetdeck.materials.QColorDialog.getColor", return_value=QColor("#ac2167")):
        panel.custom.click()
    assert QColor.fromRgbF(*owner.view.tint).name() == "#ac2167"
    owner.apply_parts.assert_not_called()
    owner.active = "two"
    panel.refresh()
    assert not panel.parts.isHidden() and panel.split.isHidden()
    assert panel.part.count() == 2 and panel.reference.count() == 1
    panel.part.setCurrentIndex(1)
    state = owner.items["two"]["assembly"]
    assert state["ref"] == 0 and state["index"] == 1
    panel.visibility(solo=True)
    assert state["visible"] == [False, True] and not panel.visible.isEnabled()
    panel.visibility(all_parts=True)
    assert all(state["visible"])
    panel.move_part("stack")
    assert state["offsets"][1] == (-6.0, -6.0, -3.0)
    panel.move_part("reset")
    assert state["offsets"][1] == (0, 0, 0)
    panel.swatches[2].click()
    assert state["colors"][0] == DEFAULT and state["colors"][1] != DEFAULT
    i18n.configure("en")
    panel.refresh()
    assert i18n.tr("Zentrieren") in [b.text() for b in panel.findChildren(QPushButton)]
    owner.active = "one"
    panel.refresh()
    assert panel.finish.currentText() == "Resin"
    assert QColor.fromRgbF(*owner.view.tint).name() == "#ac2167"
    np.testing.assert_array_equal(data, original)
    panel.close()
    print("Materials and parts checks passed.")


if __name__ == "__main__":
    main()
