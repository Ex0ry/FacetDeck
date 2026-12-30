"""Bounded caches for immutable model arrays. Only the viewport owns GL resources."""

from collections import OrderedDict
from threading import Lock
from weakref import ref

from PySide6.QtGui import QMatrix4x4, QQuaternion

ANGLES = {
    "Iso": (-57, 0, -36),
    "samples": (-47, 0, -26),
    "Oben": (0, 0, 0),
    "Vorne": (-90, 0, 0),
    "Rechts": (-90, 0, -90),
}
_bounds = OrderedDict()
_lock = Lock()


def prepare_fit(data, view="Iso"):
    """Prime the exact initial camera in the import worker before handing off to Qt."""
    return projected_bounds(data, QQuaternion.fromEulerAngles(*ANGLES[view]))


def projected_bounds(data, rotation):
    import numpy as np

    matrix = QMatrix4x4()
    matrix.rotate(rotation)
    axes = np.array(matrix.data(), dtype="f4").reshape(4, 4)[:3, :2]
    key = (id(data), axes.tobytes())
    with _lock:
        item = _bounds.get(key)
        if item and item[0]() is data:
            _bounds.move_to_end(key)
            return item[1]

    # Keep the strided xyz view, reducing a single scalar projection at a time.
    # A packed xy copy plus reshaped xyz would otherwise cost 60 bytes per face.
    low, high = [], []
    for axis in axes.T:
        lo, hi = float("inf"), float("-inf")
        for start in range(0, len(data), 65536):
            values = np.einsum("ijk,k->ij", data[start : start + 65536, :, :3], axis)
            lo = min(lo, float(values.min()))
            hi = max(hi, float(values.max()))
        low.append(lo)
        high.append(hi)
    with _lock:
        _bounds[key] = ref(data), (low, high)
        if len(_bounds) > 128:
            _bounds.popitem(last=False)
    return low, high


class Mesh:
    """One VAO with optional per-face attributes, owned by a single context."""

    def __init__(self, gl, data):
        self.data = ref(data)
        self.vao = gl.glGenVertexArrays(1)
        gl.glBindVertexArray(self.vao)
        self.vertices = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vertices)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STATIC_DRAW)
        for i in [0, 1]:
            gl.glEnableVertexAttribArray(i)
            gl.glVertexAttribPointer(i, 3, gl.GL_FLOAT, False, 24, gl.ctypes.c_void_p(i * 12))
        self.attributes = {}
        self.size = data.nbytes

    def attribute(self, gl, index, source):
        import numpy as np

        previous = self.attributes.get(index)
        if previous and previous[0]() is source and source is not None:
            return
        if previous:
            _, buffer, size = self.attributes.pop(index)
            gl.glDisableVertexAttribArray(index)
            gl.glDeleteBuffers(1, [buffer])
            self.size -= size
        if source is None:
            return
        if index == 2:
            values = np.repeat(np.asarray(source, dtype="f4"), 3, axis=0)
            count, kind = 3, gl.GL_FLOAT
        else:
            values = np.repeat(source.view("u1"), 3)
            count, kind = 1, gl.GL_UNSIGNED_BYTE
        buffer = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, buffer)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, values.nbytes, values, gl.GL_STATIC_DRAW)
        gl.glVertexAttribPointer(index, count, kind, False, 0, gl.ctypes.c_void_p(0))
        gl.glEnableVertexAttribArray(index)
        self.attributes[index] = ref(source), buffer, values.nbytes
        self.size += values.nbytes

    def release(self, gl):
        gl.glDeleteVertexArrays(1, [self.vao])
        buffers = [self.vertices, *(a[1] for a in self.attributes.values())]
        gl.glDeleteBuffers(len(buffers), buffers)


class MeshCache:
    """Context-local LRU. The visible mesh alone may exceed the budget."""

    def __init__(self, budget):
        self.budget = budget
        self.entries = OrderedDict()

    def bind(self, gl, data, colors, issues):
        key = id(data)
        mesh = self.entries.pop(key, None)
        if mesh is not None and mesh.data() is not data:
            mesh.release(gl)
            mesh = None
        required = data.nbytes + len(data) * (
            36 * (colors is not None) + 3 * (issues is not None)
        )
        self.trim(gl, required)
        if mesh is None:
            mesh = Mesh(gl, data)
        else:
            gl.glBindVertexArray(mesh.vao)
        self.entries[key] = mesh
        mesh.attribute(gl, 2, colors)
        mesh.attribute(gl, 3, issues)

    def trim(self, gl, required=0):
        total = required + sum(entry.size for entry in self.entries.values())
        for key, entry in list(self.entries.items()):
            if entry.data() is None or total > self.budget or len(self.entries) >= 32:
                self.entries.pop(key).release(gl)
                total -= entry.size

    def clear(self, gl):
        for mesh in self.entries.values():
            mesh.release(gl)
        self.entries.clear()
