import time

start = time.perf_counter()
from viewer import QApplication, Window, QSurfaceFormat, QTimer, ROOT, SETTINGS
import trimesh
import tempfile
from pathlib import Path
import numpy as np


def measure():
    print(round((time.perf_counter() - start) * 1000), win.info.text(), flush=True)
    view = win.view
    image = view.grabFramebuffer()
    assert not image.isNull()
    win.grab().save(str(ROOT / "check.png"))
    colors = np.frombuffer(image.bits(), dtype="u1").reshape(-1, 4)
    assert np.ptp(colors[:, 1]) > 60
    if win.tabs.count() == 1:
        win.wire.click()
        assert view.wire
        win.shaded.click()
        assert not view.wire
        win.orient("Oben")
        win.orient("Iso")
        win.zoom(2)
        global zoom
        zoom = view.zoom
        win.open(str(folder / "Rad.stl"))
    else:
        win.tabs.setCurrentIndex(0)
        assert win.view.zoom == zoom
        win.fit()
        panel = win.panel
        panel.heat.click()
        assert win.view.heat
        panel.heat.click()
        panel.check.click()
        while panel.task:
            app.processEvents()
            time.sleep(0.01)
        assert win.items[win.active]["stats"]["sealed"]
        app.processEvents()
        assert "Volumen" in panel.report.text()
        win.grab().save(str(ROOT / "preview.png"))
        panel.launch("X")
        while panel.task:
            app.processEvents()
            time.sleep(0.01)
        assert win.items[win.active]["modified"]
        panel.undo.click()
        assert not win.items[win.active]["modified"]
        win.close_tab(0)
        win.close_tab(0)
        win.resize(810, 560)
        win.tabs.show()
        win.tabs.blockSignals(True)
        for i in range(12):
            idx = win.tabs.addTab(f"Montagehalterung-mit-sehr-langem-Namen-{i:02}.step")
            win.tabs.setTabData(idx, str(idx))
            win.items[str(idx)] = {}
        win.tabs.setCurrentIndex(11)
        app.processEvents()
        win.tabs.grab().save(str(ROOT / "overflow.png"))
        from PySide6.QtWidgets import QTabBar

        win.tabs.blockSignals(False)
        win.tabs.currentChanged.disconnect(win.switch)
        # Signals were blocked for fixture insertion. Close the final tab via its button.
        win.tabs.tabButton(11, QTabBar.RightSide).click()
        assert win.tabs.count() == 11
        win.tabs.blockSignals(True)
        while win.tabs.count():
            win.close_tab(0)
        win.tabs.blockSignals(False)
        win.switch(-1)
        assert not win.items and not win.active
        app.quit()


def ready():
    if win.view and win.view.data is not None and not win.reader:
        measure()
    QTimer.singleShot(30, ready)


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    trimesh.creation.annulus(r_min=8, r_max=20, height=10, sections=120).export(
        folder / "Ring.stl"
    )
    trimesh.creation.icosphere(subdivisions=6).export(folder / "Rad.stl")
    import viewer

    viewer.SETTINGS = viewer.QSettings(
        str(folder / "test.ini"), viewer.QSettings.IniFormat
    )
    app = QApplication([])
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    win = Window()
    win.show()
    print("Window (ms)", round((time.perf_counter() - start) * 1000), flush=True)
    win.grab().save(str(ROOT / "empty.png"))
    win.open(str(folder / "Ring.stl"))
    QTimer.singleShot(30, ready)
    QTimer.singleShot(12000, app.quit)
    app.exec()
    assert win.tabs.count() == 0
