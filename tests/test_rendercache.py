"""Generated fixtures for camera bounds, GPU residency and interaction."""

import gc
from weakref import ref

import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QMatrix4x4, QQuaternion, QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facetdeck.rendercache import ANGLES, MeshCache, prepare_fit, projected_bounds
from facetdeck.viewport import View


def bounds():
    data = np.random.default_rng(42).random((65537, 3, 6), dtype="f4")
    rotation = QQuaternion.fromEulerAngles(*ANGLES["Iso"])
    matrix = QMatrix4x4()
    matrix.rotate(rotation)
    xy = data[:, :, :3].reshape(-1, 3) @ np.array(matrix.data()).reshape(4, 4)[:3, :2]
    low, high = prepare_fit(data)
    np.testing.assert_allclose(low, xy.min(axis=0), atol=1e-6)
    np.testing.assert_allclose(high, xy.max(axis=0), atol=1e-6)
    assert projected_bounds(data, rotation)[0] is low
    assert prepare_fit(data, "Oben")[0] is not low
    weak = ref(data)
    del data
    gc.collect()
    assert weak() is None


def residency(view):
    gl = view.gl
    a = np.zeros((12, 3, 6), dtype="f4")
    b, c = a.copy(), a.copy()
    cache = MeshCache(a.nbytes * 2)
    cache.bind(gl, a, None, None)
    first = cache.entries[id(a)].vertices
    cache.bind(gl, b, None, None)
    cache.bind(gl, a, None, None)
    assert cache.entries[id(a)].vertices == first
    cache.bind(gl, c, None, None)
    assert list(cache.entries) == [id(a), id(c)]
    assert gl.glIsBuffer(first)
    colors = np.ones((len(a), 3), dtype="f4")
    flags = np.ones(len(a), dtype=bool)
    cache.bind(gl, a, colors, flags)
    mesh = cache.entries[id(a)]
    assert list(cache.entries) == [id(a)]
    assert mesh.size == a.nbytes + 39 * len(a)
    old_color = mesh.attributes[2][1]
    cache.bind(gl, a, None, flags)
    assert not gl.glIsBuffer(old_color) and 2 not in mesh.attributes
    assert mesh.vertices == first and 3 in mesh.attributes
    cache.bind(gl, a, colors, None)
    assert 3 not in mesh.attributes
    assert mesh.attributes[2][0]() is colors
    del a
    cache.trim(gl)
    assert not gl.glIsBuffer(first)
    cache.bind(gl, b, None, None)
    cache.clear(gl)
    assert not cache.entries


def gestures(view):
    data = np.zeros((200_000, 3, 6), dtype="f4")
    data[0, :, :2] = [[-0.4, -0.3], [0.4, -0.3], [0, 0.4]]
    data[:, :, 5] = 1
    view.data = data
    view.home("Oben")
    pos = QPoint(180, 90)
    center = QPointF(view.width() / 2, view.height() / 2)
    before = (QPointF(pos) - center - view.pan) / view.zoom
    zoom = view.zoom
    QTest.mouseDClick(view, Qt.LeftButton, Qt.ShiftModifier, pos)
    assert view.zoom == 2 * zoom
    assert ((QPointF(pos) - center - view.pan) / view.zoom - before).manhattanLength() < 1e-5
    assert view.motion.isActive()
    view.makeCurrent()
    view.paintGL()
    view.doneCurrent()
    assert view.preview is not None and view.preview.isValid()
    QTest.qWait(240)
    assert not view.motion.isActive()
    assert not view.grabFramebuffer().isNull()
    clicks = []
    view.surfacePicked.connect(clicks.append)
    view.picking_surface = True
    QTest.mouseClick(view, Qt.LeftButton, pos=pos)
    QTest.mousePress(view, Qt.LeftButton, pos=pos)
    QTest.mouseMove(view, pos + QPoint(40, 0))
    QTest.mouseRelease(view, Qt.LeftButton, pos=pos)
    assert clicks == [QPointF(pos)]
    view.set_measuring(True)
    view.data = None
    assert not getattr(view, "_pick_job", None) and not view.points


def main():
    bounds()
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    view = View()
    view.resize(480, 360)
    view.show()
    app.processEvents()
    view.makeCurrent()
    residency(view)
    view.doneCurrent()
    gestures(view)
    view.close()
    print("Rendering cache and gesture checks passed")


if __name__ == "__main__":
    main()
