import numpy as np

from facetdeck.measure import distance, pick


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
    print("Measurement checks passed")


if __name__ == "__main__":
    main()
