"""Rendered regression for a shared plate with a through bore and unequal heights."""

import sys
from pathlib import Path

import numpy as np
import trimesh
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QSurfaceFormat
from PySide6.QtWidgets import QApplication

from facetdeck.viewport import View


def plate():
    ring = trimesh.creation.annulus(r_min=10, r_max=25, height=40, sections=96)
    ring.apply_translation((-50, 0, 0))
    block = trimesh.creation.box(extents=(40, 40, 12))
    block.apply_translation((50, 0, -14))
    mesh = trimesh.util.concatenate((ring, block))
    vertices = mesh.triangles / 200
    normals = np.broadcast_to(mesh.face_normals[:, None, :], vertices.shape)
    return np.concatenate((vertices, normals), axis=2).astype("f4")


def frame(view, name):
    image = view.grabFramebuffer().convertToFormat(QImage.Format_RGBA8888)
    if len(sys.argv) > 1:
        assert image.save(str(Path(sys.argv[1]) / (name + ".png")))
    data = np.frombuffer(image.bits(), "u1").reshape(image.height(), image.bytesPerLine())
    return (
        data[:, : 4 * image.width()].reshape(image.height(), image.width(), 4)[:, :, :3].copy()
    )


def check(view):
    view.data = plate()
    view.model_span = 200
    view.floor = -0.1
    view.layer_height = 0
    view.home("Oben")
    view.zoom = 1
    view.section = 0.5
    image = frame(view, "top")

    # Sample world-space positions, independent of screen pixel density.
    def cut(x):
        red, green, blue = image[image.shape[0] // 2, int((0.5 + x / 200) * image.shape[1])]
        return red > 230 and 120 < green < 180 and blue < 90

    assert cut(-68) and cut(-32)
    assert not cut(-50) and not cut(0) and not cut(50)
    view.section = 0.2
    image = frame(view, "low")
    assert cut(-68) and cut(50) and not cut(-50)
    view.home("Iso")
    frame(view, "angled")
    view.section = 1
    plain = frame(view, "plain")
    view.layer_height = 0.2
    layers = frame(view, "layers")
    assert (
        np.count_nonzero(np.any(plain != layers, axis=2))
        > 0.05 * layers.shape[0] * layers.shape[1]
    )
    view.home("Vorne")
    view.zoom = 10
    view.pan = QPointF(view.zoom * view.width() / 4, 0)
    close = frame(view, "close")
    # At 10x a 200 mm model spans ten frame widths. The central 10 mm
    # contains exactly 50 layers at 0.2 mm, regardless of display scaling.
    profile = close[len(close) // 4 : 3 * len(close) // 4, close.shape[1] // 2, 1]
    dark = profile < (int(profile.min()) + int(profile.max())) / 2
    assert 49 <= np.count_nonzero(dark[1:] & ~dark[:-1]) <= 51


if __name__ == "__main__":
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    view = View()
    view.resize(640, 640)
    view.show()
    app.processEvents()
    check(view)
    view.close()
    print("Shared plate section and layer checks passed")
