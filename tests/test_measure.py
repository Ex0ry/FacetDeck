from threading import Event
from types import SimpleNamespace
from weakref import ref

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QQuaternion

from facetdeck import measure
from facetdeck.measure import distance, pick


def check_index():
    # A shuffled grid with a partial final group, overlapping layers and a
    # duplicate face. The flat scan is the reference for depth and draw order.
    grid = np.indices((129, 129)).reshape(2, -1).T
    data = np.zeros((2, len(grid), 3, 6), dtype="f4")
    data[:, :, :, :2] = (grid[:, None, :] + [[0, 0], [1, 0], [0, 1]] - 64) / 132
    data[1, :, :, 2] = 0.125
    data = data.reshape(-1, 3, 6)
    data = np.concatenate((data, data[-1:]))
    np.random.default_rng(42).shuffle(data)
    view = SimpleNamespace(
        data=data,
        width=lambda: 800,
        height=lambda: 600,
        zoom=10,
        pan=QPointF(5, 10),
        rot=QQuaternion(),
        floor=-0.125,
        section=1.0,
        points=[],
        update=lambda: None,
    )
    center = QPointF(405, 310)
    measure.prepare_pick(view)
    job = view._pick_job
    job[2].result(timeout=10)
    measure.prepare_pick(view)
    assert view._pick_job is job
    for view.rot in (QQuaternion(), QQuaternion.fromEulerAngles(33, 40, -20)):
        for view.section in (1.0, 0.5):
            for position in (center, center + QPointF(12, -14), center + QPointF(4800, 0)):
                rotation, xy, scale, plane, candidates = measure._query(view, position)
                assert candidates is not None and len(candidates) < len(data) // 2
                expected = measure._intersect(data, rotation, xy, plane)
                face = measure.pick_face(view, position)
                assert face == (expected[0] if expected is not None else None)
                expected_point = pick(data, rotation, xy, scale, plane)
                view.points.clear()
                measure.measure_at(view, position)
                if expected_point is None:
                    assert not view.points
                else:
                    point, kind = view.points[0]
                    assert kind == expected_point[1]
                    np.testing.assert_array_equal(point, expected_point[0])

    # Hold the worker busy while replacing geometry. Neither a pending task
    # nor a completed index may retain the old array or supply stale indices.
    gate = Event()
    blocker = measure._builder.submit(gate.wait, 10)
    try:
        view.rot = QQuaternion()
        view.section = 1.0
        view.data = data.copy()
        old = ref(view.data)
        measure.prepare_pick(view)
        pending = view._pick_job[2]
        assert not pending.done()
        assert measure.pick_face(view, center) is not None
        view.data = data[:1].copy()
        assert measure.pick_face(view, center) is None
        assert pending.cancelled() and old() is None
        view.data = None
        measure.prepare_pick(view)
        assert view._pick_job is None
        assert measure.pick_face(view, center) is None
    finally:
        gate.set()
        blocker.result(timeout=10)


def main():
    data = np.zeros((3, 3, 6), dtype="f4")
    data[:, :, :2] = [[0, 0], [0.5, 0], [0, 0.5]]
    data[1, :, 2] = 0.25
    data[2, :, :3] = 0
    rotation = np.eye(3)
    vertex, kind = pick(data, rotation, [0.01, 0.01], 500, 2)
    assert kind == "Punkt"
    np.testing.assert_allclose(vertex, [0, 0, 0.25])
    edge, kind = pick(data, rotation, [0.2, 0.005], 500, 2)
    assert kind == "Kante"
    np.testing.assert_allclose(edge, [0.2, 0, 0.25])
    face, kind = pick(data, rotation, [0.15, 0.2], 500, 0.1)
    assert kind == "Fläche"
    np.testing.assert_allclose(face, [0.15, 0.2, 0])
    length, delta = distance(vertex, face, 100)
    np.testing.assert_allclose(delta, [15, 20, -25])
    assert np.isclose(length, np.sqrt(1250))
    assert pick(data, rotation, [0.4, 0.4], 500, 2) is None
    assert pick(data, rotation, [0.1, 0.1], 500, -0.1) is None
    rotation = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])
    point, kind = pick(data, rotation, [-0.2, 0.15], 500, 2)
    np.testing.assert_allclose(point, [0.15, 0.2, 0.25])
    check_index()
    import trimesh

    from facetdeck.models import prepare

    ring = trimesh.creation.annulus(r_min=3, r_max=10, height=8, sections=64)
    data = prepare(ring.triangles, "stl")[0]
    for z in (-0.12, 0.0, 0.15):
        assert pick(data, np.eye(3), [0, 0], 500, z) is None
        point, kind = pick(data, np.eye(3), [0.3, 0.01], 500, z)
        assert kind == "Fläche"
        np.testing.assert_allclose(point, [0.3, 0.01, z], atol=1e-6)
    print("Measurement checks passed")


if __name__ == "__main__":
    main()
