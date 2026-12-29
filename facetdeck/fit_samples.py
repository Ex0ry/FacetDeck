"""Crop solid meshes in the selected print plane and build labeled fit samples in mm."""

import math
from itertools import pairwise

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, ManifoldError, Mesh64, OpType

from facetdeck.models import prepare
from facetdeck.packing import combine, pack

INVALID = "Bitte einen gültigen Bereich und unterschiedliche Toleranzen wählen."
OPEN = "Die Passprobe braucht ein geschlossenes Netz. Bitte zuerst das Netz prüfen."
EMPTY = "Der Ausschnitt enthält kein Volumen. Bereich oder Tiefe ändern."
THIN = "Die Toleranz entfernt eine Wand oder Öffnung. Bitte einen kleineren Wert wählen."
COMPLEX = "Zu viele Schichten für die Passprobe. Bitte die Schnitttiefe reduzieren."
LABEL_ERROR = "Die Lasche lässt sich nicht anbringen. Bitte die Gravur ausschalten."
FAILED = "Keine geschlossene Passprobe erzeugt. Bitte den Ausschnitt ändern."

# Screen right, screen up, towards the viewer. All bases preserve handedness.
PLANES = {"Oben": (0, 1, 2), "Vorne": (0, 2, 1), "Rechts": (1, 2, 0)}


def _crop(model, plane, bounds):
    """Bounds are centered XY coordinates and distances from the near face."""
    from facetdeck.printing import mesh_of

    mesh = mesh_of(model)
    if not mesh.is_volume:
        raise ValueError(OPEN)
    vertices = np.ascontiguousarray(mesh.vertices[:, PLANES[plane]])
    if plane == "Vorne":
        vertices[:, 2] *= -1
    solid = Manifold(Mesh64(vertices, np.ascontiguousarray(mesh.faces, dtype="u8")))
    left, bottom, right, top, near, far = bounds
    front = vertices[:, 2].max()
    box = Manifold.cube((right - left, top - bottom, far - near))
    sample = solid ^ box.translate((left, bottom, front - far))
    if sample.is_empty() or sample.volume() <= 1e-8:
        raise ValueError(EMPTY)
    return sample.translate((0, 0, -sample.bounding_box()[2]))


def _sections(solid):
    """Keep horizontal steps exact. Only sloped walls require a stack of XY slices."""
    mesh = solid.to_mesh64()
    triangles = mesh.vert_properties[mesh.tri_verts, :3]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    heights = triangles[:, :, 2]
    flat = np.ptp(heights, axis=1) < 1e-7
    tilted = (~flat) & (np.abs(normals[:, 2]) > np.linalg.norm(normals, axis=1) * 1e-7)
    levels = np.unique(np.r_[0, heights[flat, 0], heights.max()])
    if len(levels) > 1025:
        raise ValueError(COMPLEX)
    z_high = heights.max(axis=1)
    z_low = heights.min(axis=1)
    steps = 0
    for low, high in pairwise(levels):
        if high - low < 1e-7:
            continue
        sloped = tilted & (z_high > low) & (z_low < high)
        count = max(1, math.ceil((high - low) / 0.1)) if sloped.any() else 1
        steps += count
        if steps > 1024:
            raise ValueError(COMPLEX)
        dz = (high - low) / count
        for i in range(count):
            z = low + i * dz
            section = solid.slice(z + dz / 2)
            if not section.is_empty():
                yield z, dz, section


def _offset(sections, clearance):
    bands = []
    for z, height, section in sections:
        # A positive clearance removes material at BOTH the inner and outer walls.
        expanded = section.offset(-clearance, JoinType.Miter)
        if expanded.is_empty() or expanded.num_contour() != section.num_contour():
            raise ValueError(THIN)
        bands.append(expanded.extrude(height).translate((0, 0, z)))
    if not bands:
        raise ValueError(EMPTY)
    return Manifold.batch_boolean(bands, OpType.Add)


# Monoline digits need no installed font. The 0.6 mm strokes are cut 0.5 mm deep.
_DIGITS = (
    "abcdef",
    "bc",
    "abdeg",
    "abcdg",
    "bcfg",
    "acdfg",
    "acdefg",
    "abc",
    "abcdefg",
    "abcdfg",
)
_STROKES = {
    "a": (0, 4, 2.4, 0.6),
    "b": (1.8, 2, 0.6, 2.6),
    "c": (1.8, 0, 0.6, 2.6),
    "d": (0, 0, 2.4, 0.6),
    "e": (0, 0, 0.6, 2.6),
    "f": (0, 2, 0.6, 2.6),
    "g": (0, 2, 2.4, 0.6),
    "|": (0.9, 1.1, 0.6, 2.4),
    ".": (0, 0, 0.7, 0.7),
}


def _tag(solid, text):
    """Attach the engraved tab by one thin, breakable bridge at the lower edge."""
    _, ymin, _, _, _, height = solid.bounding_box()
    section = solid.slice(min(0.3, height / 2))
    if section.is_empty():
        raise ValueError(LABEL_ERROR)
    rim = np.concatenate(section.to_polygons())
    # Prefer the middle of a flat edge over the corner of the sample.
    x, y = min(rim, key=lambda p: p[1])
    for polygon in section.to_polygons():
        for a, b in zip(polygon, np.roll(polygon, 1, axis=0)):
            if max(a[1], b[1]) <= y + 1e-5 and abs(a[0] - b[0]) > 1.6:
                x = (a[0] + b[0]) / 2
                break
    tab = Manifold.cube((16, 6.6, 1.4)).translate((-8, 0, 0))
    marks = []
    cursor = -7.0
    for char in text:
        strokes = (
            _DIGITS[int(char)] if char.isdigit() else {"+": "g|", "-": "g", ".": "."}[char]
        )
        for segment in strokes:
            dx, dy, width, length = _STROKES[segment]
            marks.append(CrossSection.square((width, length)).translate((cursor + dx, 1 + dy)))
        cursor += 1.5 if char == "." else 3.2
    engraving = CrossSection.batch_boolean(marks, OpType.Add).extrude(0.6)
    tab = (tab - engraving.translate((0, 0, 0.9))).translate((x, ymin - 8.6, 0))
    bridge = Manifold.cube((1.4, y - ymin + 2.8, 0.6)).translate((x - 0.7, ymin - 2.3, 0))
    joined = solid + bridge + tab
    if len(joined.decompose()) != len(solid.decompose()):
        raise ValueError(LABEL_ERROR)
    return joined


def build_samples(model, plane, bounds, clearances, labels, bed):
    """Return a ready-to-export virtual plate with one independent group per value."""
    from facetdeck.printing import mesh_of

    if (
        plane not in PLANES
        or len(bounds) != 6
        or not np.isfinite(bounds).all()
        or bounds[0] >= bounds[2]
        or bounds[1] >= bounds[3]
        or not 0 <= bounds[4] < bounds[5]
        or not 1 <= len(clearances) <= 4
        or any(not -1 <= v <= 1 or round(v, 2) != v for v in clearances)
        or len(set(clearances)) != len(clearances)
    ):
        raise ValueError(INVALID)
    try:
        cropped = _crop(model, plane, bounds)
        components = len(cropped.decompose())
        sections = list(_sections(cropped)) if any(clearances) else []
        samples, names = [], []
        for value in clearances:
            sample = _offset(sections, value) if value else cropped
            if value and len(sample.decompose()) != components:
                raise ValueError(THIN)
            name = f"{value:+.2f}"
            if labels:
                sample = _tag(sample, name)
            mesh = sample.to_mesh64()
            samples.append(prepare(mesh.vert_properties[mesh.tri_verts, :3], "stl"))
            names.append(name + " mm")
        plate, groups = combine(samples, names)
        plate, groups = pack(plate, groups, [True] * len(groups), bed, 3.0, prefer_row=True)
        if not mesh_of(plate).is_volume:
            raise ValueError(FAILED)
        return plate, groups
    except ManifoldError as exc:
        raise ValueError(FAILED) from exc
