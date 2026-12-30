"""Evaluate triangulated topology, winding and texture density in scene units."""

from collections import defaultdict
from math import isfinite, sqrt


def audit(vertices, triangles, uv=None, resolution=1024):
    if (
        not vertices
        or not triangles
        or any(len(p) != 3 or not all(map(isfinite, p)) for p in vertices)
    ):
        raise ValueError("finite XYZ and nonempty triangles required")
    if uv is not None and (
        len(uv) != len(triangles) or type(resolution) is not int or resolution < 1
    ):
        raise ValueError("one UV triangle per face, square map required")
    edges = defaultdict(list)
    degenerate = []
    collapsed = []
    surface = area = 0.0
    for f, ids in enumerate(triangles):
        if len(ids) != 3 or any(
            type(k) is not int or not 0 <= k < len(vertices) for k in ids
        ):
            raise ValueError(f"invalid indices at {f}")
        a, b, c = [vertices[i] for i in ids]
        x, y, z = (u - v for u, v in zip(b, a))
        r, s, t = (u - v for u, v in zip(c, a))
        face = 0.5 * sqrt(
            (y * t - z * s) ** 2 + (z * r - x * t) ** 2 + (x * s - y * r) ** 2
        )
        if face <= 1e-12:
            degenerate.append(f)
        surface += face
        for i, j in zip(ids, (*ids[1:], ids[0])):
            edges[min(i, j), max(i, j)].append(i < j)
        if uv is not None:
            if len(uv[f]) != 3 or any(
                len(p) != 2 or not all(map(isfinite, p)) for p in uv[f]
            ):
                raise ValueError("invalid loop UV")
            (x, y), (a, b), (c, d) = uv[f]
            size = 0.5 * abs((a - x) * (d - y) - (b - y) * (c - x))
            if size <= 1e-12:
                collapsed.append(f)
            if face > 1e-12:
                area += size
    return dict(
        triangles=len(triangles),
        boundary=sum(len(v) == 1 for v in edges.values()),
        nonmanifold=sum(len(v) > 2 for v in edges.values()),
        orientation=sum(len(v) == 2 and v[0] == v[1] for v in edges.values()),
        degenerate=degenerate,
        collapsed_uv=collapsed,
        texels_per_unit=resolution * sqrt(area / surface)
        if surface > 1e-12 and uv is not None
        else None,
    )


def evaluated(obj, resolution=1024):
    """Read current evaluated geometry including modifiers. Does not alter the source."""
    import bpy

    if obj.type != "MESH":
        raise ValueError("mesh required")
    dep = bpy.context.evaluated_depsgraph_get()
    node = obj.evaluated_get(dep)
    mesh = node.to_mesh()
    try:
        mesh.calc_loop_triangles()
        uv = mesh.uv_layers.active
        result = audit(
            [tuple(node.matrix_world @ v.co) for v in mesh.vertices],
            [tuple(t.vertices) for t in mesh.loop_triangles],
            [[tuple(uv.data[i].uv) for i in t.loops] for t in mesh.loop_triangles]
            if uv
            else None,
            resolution,
        )
        result.update(
            name=obj.name,
            materials=[m.name if m else None for m in mesh.materials],
            scale=list(obj.scale),
        )
        return result
    finally:
        node.to_mesh_clear()
