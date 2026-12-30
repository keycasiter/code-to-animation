"""Corresponding drawing contours, aligned joint landmarks and time-coded facial poses."""

from math import dist, isfinite


def _area(p):
    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    if len(p) < 3 or any(len(q) != 2 or not all(map(isfinite, q)) for q in p):
        raise ValueError("need finite 2D points")
    edges = list(zip(p, p[1:] + p[:1]))
    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in edges)
    if abs(area) < 1e-10 or any(dist(a, b) < 1e-8 for a, b in edges):
        raise ValueError("collapsed contour")
    for i, (a, b) in enumerate(edges):
        for j, (c, d) in enumerate(edges[i + 2 :], i + 2):
            if i == 0 and j == len(p) - 1:
                continue
            if any(
                max(a[k], b[k]) < min(c[k], d[k]) or max(c[k], d[k]) < min(a[k], b[k])
                for k in (0, 1)
            ):
                continue
            if (
                turn(a, b, c) * turn(a, b, d) <= 0
                and turn(c, d, a) * turn(c, d, b) <= 0
            ):
                raise ValueError("self-intersection")
    return area


def inbetween(start, end, u, offset=None):
    """Closed contours, no repeated endpoint. Offset indexes end after winding correction."""
    a, b = list(start), list(end)
    if len(a) != len(b) or not 0 <= u <= 1:
        raise ValueError("match anchors and bound time")
    orientation = _area(a)
    if _area(b) * orientation < 0:
        b.reverse()
    if offset is None:
        offset = min(
            range(len(a)),
            key=lambda k: sum(
                dist(p, b[(i + k) % len(a)]) ** 2 for i, p in enumerate(a)
            ),
        )
    if type(offset) is not int or not 0 <= offset < len(a):
        raise ValueError("anchor offset")
    out = [
        tuple(x + (y - x) * u for x, y in zip(p, b[(i + offset) % len(b)]))
        for i, p in enumerate(a)
    ]
    if _area(out) * orientation <= 0:
        raise ValueError("flipped contour")
    return out


def retarget(joints, bones, root):
    """Aligned world landmarks. Bones are parent-first (from, to, target length)."""
    if not bones or any(
        len(v) != 3 or not all(map(isfinite, v)) for v in [root, *joints.values()]
    ):
        raise ValueError("need XYZ joints")
    out = {bones[0][0]: tuple(root)}
    for a, b, length in bones:
        if (
            a not in out
            or a not in joints
            or b not in joints
            or b in out
            or not isfinite(length)
            or length <= 0
        ):
            raise ValueError(f"bad bone {a}/{b}")
        size = dist(joints[a], joints[b])
        if size < 1e-8:
            raise ValueError("coincident joints")
        out[b] = tuple(
            z + (y - x) * length / size for x, y, z in zip(joints[a], joints[b], out[a])
        )
    return out


def mouth(cues, t, fade):
    """Box-filter aligned viseme intervals. Missing weight means neutral."""
    if not isfinite(t) or not isfinite(fade) or fade < 0:
        raise ValueError("time or fade")
    prev = 0
    out = {}
    for a, b, key in cues:
        if (
            not isinstance(key, str)
            or not key.strip()
            or not prev <= a < b
            or not isfinite(b)
        ):
            raise ValueError("overlap or invalid viseme")
        v = (
            max(0, min(t + fade, b) - max(t - fade, a)) / (2 * fade)
            if fade
            else float(a <= t < b)
        )
        if v:
            out[key] = out.get(key, 0) + v
        prev = b
    return out


def skin(name, color, *, scatter=0.22, scale=0.0015):
    """Scene linear color, distances in metres. Starting point for a skin study."""
    if (
        len(color) != 3
        or not all(0 <= c <= 1 for c in (*color, scatter))
        or not 0 < scale < 1
    ):
        raise ValueError("linear color, scatter and radius")
    from .studio import surface

    mat = surface(name, color, 0.42, 0, 0.12, 340)
    p = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Subsurface Weight"].default_value = scatter
    p.inputs["Subsurface Radius"].default_value = (1, 0.38, 0.18)
    p.inputs["Subsurface Scale"].default_value = scale
    for n in mat.node_tree.nodes:
        if n.type == "BUMP":
            n.inputs["Distance"].default_value = scale * 0.08
    return mat


def belly(start, end, volume, *, pole=(0, 1, 0), segments=32, sides=20):
    """Closed spindle between attachments. Preserve discrete volume, no tissue solver."""
    from math import cos, sin, tau, sqrt, pi

    if (
        any(len(v) != 3 or not all(map(isfinite, v)) for v in (start, end, pole))
        or not isfinite(volume)
        or volume <= 0
        or any(type(i) is not int or i < 4 for i in (segments, sides))
    ):
        raise ValueError(
            "finite attachments, positive volume and valid tessellation required"
        )

    def unit(v):
        n = dist(v, (0, 0, 0))
        if n < 1e-9:
            raise ValueError("coincident attachments or parallel pole")
        return tuple(x / n for x in v)

    def cross(a, b):
        x, y, z = a
        r, s, t = b
        return y * t - z * s, z * r - x * t, x * s - y * r

    length = dist(start, end)
    axis = unit(tuple(y - x for x, y in zip(start, end)))
    u = unit(cross(axis, pole))
    v = cross(axis, u)
    profile = [sin(pi * j / segments) ** 0.78 for j in range(segments + 1)]
    profile[-1] = 0.0
    # Sum the polygonal frusta of a unit-radius profile.
    k = sides * sin(tau / sides) * length / (6 * segments)
    scale = sqrt(
        volume / (k * sum(a * a + a * b + b * b for a, b in zip(profile, profile[1:])))
    )
    points = [tuple(start)]
    for j in range(1, segments):
        for i in range(sides):
            t = tau * i / sides
            points.append(
                tuple(
                    start[q]
                    + axis[q] * length * j / segments
                    + scale * profile[j] * (cos(t) * u[q] + sin(t) * v[q])
                    for q in range(3)
                )
            )
    last = len(points)
    points.append(tuple(end))
    faces = []
    for i in range(sides):
        a, b = 1 + i, 1 + (i + 1) % sides
        faces.append((0, b, a))
        for j in range(segments - 2):
            faces.extend([(a, b, a + sides), (b, b + sides, a + sides)])
            a += sides
            b += sides
        faces.append((a, b, last))
    return points, faces
