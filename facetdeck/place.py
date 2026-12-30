"""Place a selected external face on the bed while retaining the other plate parts."""

import numpy as np

from facetdeck.assembly import picked_part
from facetdeck.models import prepare


def lay_face(item, triangle):
    import trimesh

    data, size, ext = item.get("source_model", item["model"])
    groups = item.get("groups") or [("", 0, len(data))]
    state = item.get("assembly", {})
    visible = state.get("visible", [True] * len(groups))
    offsets = list(state.get("offsets", [(0.0, 0.0, 0.0)] * len(groups)))
    part = picked_part(groups, visible, triangle)
    _, start, stop = groups[part]
    # The visible preview and source may have different centers and hidden parts.
    normal = item["model"][0][triangle, 0, 3:].astype(float)
    if np.linalg.norm(normal) < 1e-8:
        raise ValueError("Bitte eine sichtbare Modellfläche anklicken.")
    points = data[:, :, :3].astype(float) * float(size.max())
    selected = points[start:stop]
    center = (selected.min(axis=(0, 1)) + selected.max(axis=(0, 1))) / 2
    rotation = trimesh.geometry.align_vectors(normal, [0, 0, -1])[:3, :3]
    selected[:] = (selected - center) @ rotation.T
    low = selected[:, :, 2].min()
    index = triangle - sum(
        b - a for (_, a, b), show in zip(groups[:part], visible[:part], strict=True) if show
    )
    tolerance = float(size.max()) * 1e-6
    if abs(selected[index, 0, 2] - low) > tolerance:
        raise ValueError("Wähle eine äußere Fläche, auf der das Teil aufliegen kann.")
    # Keep XY position, including user-entered offsets. Do not move unrelated parts.
    selected[:, :, :2] += center[:2]
    selected[:, :, 2] += -float(size[2]) / 2 - low
    offsets[part] = (*offsets[part][:2], 0.0)
    return prepare(points, ext), groups, offsets
