"""Geometry operations in the current print orientation. Model units are treated as mm."""

import os
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from facetdeck.models import STL_RECORD


def mesh_of(model):
    import trimesh

    data, size, _ = model
    points = data[:, :, :3].reshape(-1, 3).astype(float) * size.max()
    faces = np.arange(len(points)).reshape(-1, 3)
    mesh = trimesh.Trimesh(points, faces, process=False)
    mesh.merge_vertices(digits_vertex=6)
    return mesh


def edge_counts(mesh):
    return np.bincount(mesh.edges_unique_inverse, minlength=len(mesh.edges_unique))


def score(mesh, down, threshold):
    """Project onto the proposed downward direction without copying the mesh."""
    heights = np.einsum("ij,j->i", mesh.vertices, down)
    # Match the shader's normalized build-plane tolerance in model units.
    floor = heights.max() - mesh.extents.max() * 1e-6
    contact = (heights[mesh.faces] >= floor).all(axis=1)
    steep = np.einsum("ij,j->i", mesh.face_normals, down) > threshold
    return mesh.area_faces[steep & ~contact].sum(), mesh.area_faces[contact].sum()


def candidates(mesh):
    # Identity wins exact ties. Keep the six axis-aligned starts, plus up to twelve
    # dominant surface directions. Aggregate coplanar triangles by rounded normal.
    for index in (2, 0, 1):
        for sign in (-1, 1):
            yield ("+" if sign > 0 else "-") + "XYZ"[index], sign * np.eye(3)[index]
    keys = np.round(mesh.face_normals, 4)
    _, first, ids = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    weights = np.bincount(ids.ravel(), weights=mesh.area_faces)
    added = 0
    for i in np.argsort(-weights, kind="stable"):
        normal = mesh.face_normals[first[i]]
        if weights[i] <= 0 or np.abs(normal).max() >= 1 - 1e-12:
            continue
        yield "face", normal
        added += 1
        if added == 12:
            break


def orient(mesh, threshold, bed=None):
    """Pick a feasible print pose, then prioritize low overhang, contact and height."""
    import trimesh

    best = None
    for label, down in candidates(mesh):
        area, contact = score(mesh, down, threshold)
        turn = trimesh.geometry.align_vectors(down, [0, 0, -1])
        dims = np.array(
            [np.ptp(np.einsum("ij,j->i", mesh.vertices, row)) for row in turn[:3, :3]]
        )
        if label == "-Z":
            turn = np.eye(4)
            dims = mesh.extents
        fits = bed is None or np.all(dims <= np.asarray(bed) + 1e-5)
        if (
            not fits
            and dims[2] <= bed[2] + 1e-5
            and np.all(dims[[1, 0]] <= np.asarray(bed[:2]) + 1e-5)
        ):
            turn[:2] = turn[[1, 0]]
            turn[0] *= -1
            fits = True
        rank = (not fits, area, -contact, dims[2])
        if best is None or rank < best:
            best = rank
            selected = turn, label
    turn, label = selected
    mesh.apply_transform(turn)
    return label


def bed_support(mesh):
    """Count edge-connected shells and find shells entirely above the build plane."""
    import trimesh

    labels = trimesh.graph.connected_component_labels(mesh.face_adjacency, len(mesh.faces))
    low = np.full(labels.max() + 1, np.inf)
    z = mesh.vertices[:, 2]
    np.minimum.at(low, labels, z[mesh.faces].min(axis=1))
    raised = low > z.min() + mesh.extents.max() * 1e-6
    return len(low), int(raised.sum()), raised[labels]


def thin_faces(mesh, width):
    """Probe inward along face normals, stopping at the first material exit."""
    from manifold3d import Manifold, Mesh64

    solid = None
    if mesh.is_volume:
        solid = Manifold(Mesh64(mesh.vertices, np.ascontiguousarray(mesh.faces, dtype="u8")))
    if solid is None or solid.is_empty():
        raise ValueError("Für die Wandprüfung ist ein geschlossenes Volumen erforderlich.")

    # Use the same deterministic sample on every run. Limit rays on dense meshes.
    count = len(mesh.faces)
    ids = np.linspace(0, count - 1, min(count, 16000), dtype=int)
    flags = np.zeros(count, dtype=bool)
    epsilon = max(mesh.extents.max() * 1e-8, 1e-7)
    normals = mesh.face_normals[ids]
    centers = mesh.vertices[mesh.faces[ids]].mean(axis=1)
    for index, center, normal in zip(ids, centers, normals, strict=True):
        hits = solid.ray_cast(center - normal * epsilon, center - normal * width)
        if hits and np.dot(hits[0].normal, normal) < -0.5:
            distance = epsilon + hits[0].distance * (width - epsilon)
            flags[index] = distance < width - epsilon
    return flags, len(ids)


def report(mesh, angle=45):
    counts = edge_counts(mesh)
    irregular = counts != 2
    defects = None
    if irregular.any():
        defects = irregular[mesh.edges_unique_inverse].reshape(-1, 3).any(axis=1)
    sealed = mesh.is_watertight
    volume = mesh.volume / 1000 if mesh.is_volume else None
    shells, floating, mask = bed_support(mesh)
    area, contact = score(mesh, [0, 0, -1], np.sin(np.deg2rad(angle)))
    return {
        "shells": shells,
        "floating": floating,
        "raised_faces": mask if floating else None,
        "contact": contact,
        "contact_ratio": 100 * contact / max(mesh.extents[0] * mesh.extents[1], 1e-20),
        "defects": defects,
        "open": int((counts == 1).sum()),
        "bad": int((counts > 2).sum()),
        "sealed": sealed,
        "consistent": mesh.is_winding_consistent,
        "volume": volume,
        "area": mesh.area / 100,
        "overhang": area / max(mesh.area, 1e-20) * 100,
        "angle": angle,
    }


def cap_loops(mesh):
    # Skip branches and non-planar loops. A guessed cap could erase intentional features.
    import mapbox_earcut

    edges = mesh.edges_unique[edge_counts(mesh) == 1]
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


def process(model, action, angle=45, bed=None):
    import trimesh

    mesh = mesh_of(model)
    if action == "check":
        return model, report(mesh, angle)
    if isinstance(action, tuple) and action[0] == "walls":
        return thin_faces(mesh, action[1])
    if action == "orient":
        orientation = orient(mesh, np.sin(np.deg2rad(angle)), bed)
    elif action == "repair":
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
    from facetdeck.models import prepare

    result = prepare(mesh.triangles, model[2])
    stats = report(mesh_of(result), angle)
    if action == "orient":
        stats["orientation"] = orientation
    return result, stats


def export_stl(model, path, progress=None):
    """Stream the visible triangles directly. STL needs no shared vertex index."""
    data, size, _ = model
    scale = size.max()
    floor = data[:, :, 2].min()
    path = Path(path)
    chunk = 65536
    records = np.zeros(min(chunk, len(data)), dtype=STL_RECORD)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete_on_close=False) as stream:
        stream.write(bytes(80) + len(data).to_bytes(4, "little"))
        for start in range(0, len(data), chunk):
            block = data[start : start + chunk]
            batch = records[: len(block)]
            batch["normal"] = block[:, 0, 3:]
            points = batch["points"]
            points[:] = block[:, :, :3]
            points[:, :, 2] -= floor
            points *= scale
            stream.write(batch)
            done = start + len(block)
            if progress is not None and done < len(data):
                progress(100 * done // len(data))
        stream.close()
        os.replace(stream.name, path)
    if progress is not None:
        progress(100)
