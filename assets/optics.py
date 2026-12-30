"""Rotational parts in millimetres. Positive Z is the optical axis."""

from math import acos, ceil, cos, isfinite, pi, sin, sqrt, tau


def profile(points):
    pts = [tuple(p) for p in points]
    if (
        len(set(pts)) != len(pts)
        or len(pts) < 3
        or any(not (isfinite(r) and r > 0 and isfinite(z)) for r, z in pts)
    ):
        raise ValueError("distinct finite points off axis required")

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    edges = list(zip(pts, pts[1:] + pts[:1]))
    for i, (a, b) in enumerate(edges):
        if abs(cross(pts[i - 1], a, b)) < 1e-10:
            raise ValueError("remove collinear corner")
        for c, d in edges[i + 1 :]:
            if a == d or b == c:
                continue
            if any(
                max(a[j], b[j]) < min(c[j], d[j]) or min(a[j], b[j]) > max(c[j], d[j])
                for j in [0, 1]
            ):
                continue
            if (
                cross(a, b, c) * cross(a, b, d) <= 0
                and cross(c, d, a) * cross(c, d, b) <= 0
            ):
                raise ValueError("self intersection")
    volume = pi / 3 * sum((r + s) * (r * h - s * z) for (r, z), (s, h) in edges)
    if not isfinite(volume) or abs(volume) < 1e-9:
        raise ValueError("invalid volume")
    radii, z = zip(*pts)
    return dict(
        points=pts if volume > 0 else pts[::-1],
        volume=abs(volume),
        size=[2 * max(radii)] * 2 + [max(z) - min(z)],
    )


def segments(radius, tolerance):
    """Angular samples, rounded up to a multiple of four for cardinal bounds."""
    if not (isfinite(radius) and 0 < tolerance < radius and 1 - tolerance / radius < 1):
        raise ValueError("invalid chord tolerance")
    return max(32, 4 * ceil(pi / acos(1 - tolerance / radius) / 4))


def sag(radius, r):
    if not (isfinite(radius) and 0 <= r < abs(radius)):
        raise ValueError("invalid aperture")
    return r * r / (radius + (1 if radius > 0 else -1) * sqrt(radius * radius - r * r))


def lens_mesh(aperture, thickness, lower, upper, rings=20, sides=128):
    """Signed curvature radii. The lower and upper poles lie at -/+ thickness/2."""
    if (
        type(rings) is not int
        or type(sides) is not int
        or rings < 1
        or sides < 3
        or not (
            aperture > 0
            and thickness > 0
            and isfinite(thickness)
            and thickness + sag(upper, aperture) - sag(lower, aperture) > 1e-6
        )
    ):
        raise ValueError("lens surfaces collide or have invalid sampling")
    vertices = []
    faces = []
    for sign, radius in [(-1, lower), (1, upper)]:
        pole = len(vertices)
        vertices.append((0, 0, sign * thickness / 2))
        for j in range(1, rings + 1):
            start = len(vertices)
            r = aperture * j / rings
            z = sign * thickness / 2 + sag(radius, r)
            for i in range(sides):
                v = tau * i / sides
                vertices.append((r * cos(v), r * sin(v), z))
                a, b = start + i, start + (i + 1) % sides
                strip = (
                    [(pole, a, b)]
                    if j == 1
                    else [(a - sides, a, b), (a - sides, b, b - sides)]
                )
                faces.extend(t if sign > 0 else t[::-1] for t in strip)
    h = 1 + rings * sides
    for i in range(sides):
        a = h - sides + i
        b = h - sides + (i + 1) % sides
        faces.extend([(a, b, b + h), (a, b + h, a + h)])
    return vertices, faces


def weave(u, v):
    """Periodic plain-weave relief in yarn pitches. Tile on even multiples."""
    x, y = cos(pi * u), cos(pi * v)
    return max(x * x * (0.74 + 0.24 * x * y), y * y * (0.74 - 0.24 * x * y))


def ring_uv(points, sides):
    """UVs per studio.turned face, with seams along the first corner and longitude."""
    from math import dist

    lengths = [0]
    for a, b in zip(points, points[1:] + points[:1]):
        lengths.append(lengths[-1] + dist(a, b))
    if (
        type(sides) is not int
        or sides < 3
        or len(points) < 3
        or any(a == b for a, b in zip(lengths, lengths[1:]))
    ):
        raise ValueError("invalid UV strip")
    return [
        (
            (i / sides, a / lengths[-1]),
            ((i + 1) / sides, a / lengths[-1]),
            ((i + 1) / sides, b / lengths[-1]),
            (i / sides, b / lengths[-1]),
        )
        for a, b in zip(lengths, lengths[1:])
        for i in range(sides)
    ]


def seat_clearance(
    *, aperture, thickness, lower, upper, bore, seat, step, pole, rim, margin=0
):
    """Coaxial biconvex window inside a cylindrical counterbore. Heights share one datum."""
    if not (
        all(
            isfinite(x)
            for x in (
                aperture,
                thickness,
                lower,
                upper,
                bore,
                seat,
                step,
                pole,
                rim,
                margin,
            )
        )
        and lower > 0 > upper
        and 0 < bore < aperture
        and margin >= 0
        and thickness + sag(upper, aperture) - sag(lower, aperture) > 0
    ):
        raise ValueError("expected a biconvex window and a smaller through bore")
    gaps = dict(
        radial=seat - aperture,
        axial=pole + sag(lower, bore) - step,
        guard=rim - pole - thickness,
    )
    if min(gaps.values()) <= margin:
        raise ValueError(f"insufficient clearance {gaps}")
    return gaps


def cap_bound(longest_edge, radius):
    """Conservative radial deviation for a triangle with three vertices on one spherical cap."""
    if not (isfinite(radius) and 0 < longest_edge < abs(radius) * sqrt(3)):
        raise ValueError("invalid cap radius or edge")
    q = longest_edge**2 / 3
    return q / (abs(radius) + sqrt(radius**2 - q))
