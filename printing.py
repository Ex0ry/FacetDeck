"""Geometry operations in the current print orientation. Model units are treated as mm."""

import numpy as np
import trimesh
from collections import defaultdict
from pathlib import Path
import os
import tempfile


def mesh_of(model):
    data, size, _ = model
    points = data[:, :, :3].reshape(-1, 3).astype(float) * size.max()
    faces = np.arange(len(points)).reshape(-1, 3)
    mesh = trimesh.Trimesh(points, faces, process=False)
    mesh.merge_vertices(digits_vertex=6)
    return mesh


def boundaries(mesh):
    counts = np.bincount(mesh.edges_unique_inverse, minlength=len(mesh.edges_unique))
    return mesh.edges_unique[counts == 1], int((counts > 2).sum())


def report(mesh):
    edges, bad = boundaries(mesh)
    sealed = mesh.is_watertight
    volume = mesh.volume / 1000 if mesh.is_volume else None
    mask = (mesh.face_normals[:, 2] < -0.7071068) & (
        mesh.triangles[:, :, 2].max(axis=1) > mesh.bounds[0, 2] + 1e-5
    )
    return dict(
        open=len(edges),
        bad=bad,
        sealed=sealed,
        consistent=mesh.is_winding_consistent,
        volume=volume,
        area=mesh.area / 100,
        overhang=mesh.area_faces[mask].sum() / max(mesh.area, 1e-20) * 100,
    )


def cap_loops(mesh):
    # Skip branches and non-planar loops. A guessed cap could erase intentional features.
    import mapbox_earcut

    edges, _ = boundaries(mesh)
    neighbors = defaultdict(set)
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    caps = []
    while neighbors:
        start = next(iter(neighbors))
        stack = [start]
        component = {}
        while stack:
            v = stack.pop()
            if v in neighbors:
                component[v] = neighbors.pop(v)
                stack.extend(component[v])
        if len(component) > 4096 or any(len(row) != 2 for row in component.values()):
            continue
        loop = [start]
        prev = None
        while True:
            nxt = next(v for v in component[loop[-1]] if v != prev)
            if nxt == start:
                break
            prev = loop[-1]
            loop.append(nxt)
        pts = mesh.vertices[loop]
        centered = pts - pts.mean(axis=0)
        _, singular, axes = np.linalg.svd(centered, full_matrices=False)
        if singular[1] < 1e-9 or np.abs(centered @ axes[2]).max() > max(
            0.00001, singular[0] * 1e-6
        ):
            continue
        ids = mapbox_earcut.triangulate_float64(
            centered @ axes[:2].T, np.array([len(loop)], dtype="u4")
        )
        if len(ids) == 3 * (len(loop) - 2):
            caps.extend(np.asarray(loop)[ids].reshape(-1, 3))
    if caps:
        mesh.faces = np.vstack([mesh.faces, caps])
    return len(caps)


def process(model, action):
    mesh = mesh_of(model)
    if action == "check":
        return model, report(mesh)
    if action == "repair":
        mesh.update_faces(mesh.nondegenerate_faces() & mesh.unique_faces())
        mesh.remove_unreferenced_vertices()
        if not len(mesh.faces):
            raise ValueError("Keine gültigen Flächen übrig.")
        cap_loops(mesh)
        mesh.fix_normals(multibody=False)
    elif action in ("X", "Y", "Z"):
        axis = np.eye(3)["XYZ".index(action)]
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, axis))
    elif isinstance(action, float):
        mesh.apply_scale(action)
    else:
        raise ValueError("Unbekannte Aktion")
    from models import prepare

    result = prepare(mesh.triangles, model[2])
    return result, report(mesh_of(result))


def export_stl(model, path):
    path = Path(path)
    mesh = mesh_of(model)
    mesh.apply_translation([0, 0, -mesh.bounds[0, 2]])
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        mesh.export(name, file_type="stl")
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)
