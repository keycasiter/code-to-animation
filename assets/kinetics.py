"""Deterministic curves, periodic fields and fixed-step distance constraints."""

from bisect import bisect_left
from math import dist, tau, cos, isfinite
from random import Random


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * t * (10 + t * (6 * t - 15))


def rail(points, samples=256):
    """Cubic Bézier in 2D/3D, reparameterized by approximate arc length."""
    if (
        len(points) != 4
        or len(points[0]) not in (2, 3)
        or samples < 4
        or any(len(p) != len(points[0]) or not all(map(isfinite, p)) for p in points)
    ):
        raise ValueError("four finite control points of equal dimension required")

    points = tuple(tuple(p) for p in points)

    def bezier(t):
        if all(p == points[0] for p in points):
            return points[0]
        a = 1 - t
        return tuple(
            a**3 * x + 3 * a * a * t * y + 3 * a * t * t * z + t**3 * w
            for x, y, z, w in zip(*points)
        )

    lengths = [0.0]
    previous = bezier(0)
    for i in range(1, samples + 1):
        point = bezier(i / samples)
        lengths.append(lengths[-1] + dist(previous, point))
        previous = point

    def at(fraction):
        if not 0 <= fraction <= 1:
            raise ValueError("expected distance fraction in [0,1]")
        if fraction in (0, 1) or not lengths[-1]:
            return bezier(fraction)
        d = fraction * lengths[-1]
        i = max(1, bisect_left(lengths, d))
        part = (d - lengths[i - 1]) / (lengths[i] - lengths[i - 1])
        return bezier((i - 1 + part) / samples)

    return at


def field(seed, harmonics=5):
    """Bounded smooth scalar noise. The phase repeats every turn."""
    if not isinstance(seed, (str, int)) or not 1 <= harmonics <= 24:
        raise ValueError("stable seed and 1..24 harmonics required")
    rng = Random(seed)
    terms = [
        (rng.random(), rng.uniform(-1, 1), i, 1 / i**2) for i in range(1, harmonics + 1)
    ]
    scale = sum(t[-1] for t in terms)
    return (
        lambda phase, u=0: sum(
            weight * cos(tau * (offset + freq * u + i * (phase % 1)))
            for offset, freq, i, weight in terms
        )
        / scale
    )


def chain(points, anchor, steps, dt=1 / 120, gravity=(0, 980), drag=0.01, passes=12):
    """Bake a pinned open chain with Verlet integration and position projection.
    Includes the initial pose. No collision, contact or rigid-body solver.
    """
    if (
        len(points) < 2
        or steps < 0
        or not dt > 0
        or not 0 <= drag <= 1
        or passes < 1
        or len(gravity) != 2
        or not all(map(isfinite, gravity))
    ):
        raise ValueError("invalid chain parameters")

    def vec(p):
        if len(p) != 2 or not all(map(isfinite, p)):
            raise ValueError("finite 2D vector required")
        return tuple(p)

    pos = list(map(vec, points))
    if vec(anchor(0)) != pos[0]:
        raise ValueError("anchor must match initial pose")
    lengths = [dist(a, b) for a, b in zip(pos, pos[1:])]
    if not min(lengths) > 0:
        raise ValueError("zero length link")
    old = pos[:]
    yield tuple(pos)
    for n in range(1, steps + 1):
        new = [vec(anchor(n * dt))]
        for p, q in zip(pos[1:], old[1:]):
            new.append(
                tuple(
                    x + (x - y) * (1 - drag) + g * dt * dt
                    for x, y, g in zip(p, q, gravity)
                )
            )
        for _ in range(passes):
            for i, rest in enumerate(lengths):
                a, b = new[i : i + 2]
                size = dist(a, b)
                if size < 1e-12:
                    raise ValueError("collapsed link; reduce dt")
                delta = [
                    (y - x) * (1 - rest / size) / (2 if i else 1) for x, y in zip(a, b)
                ]
                if i:
                    new[i] = tuple(x + d for x, d in zip(a, delta))
                new[i + 1] = tuple(y - d for y, d in zip(b, delta))
        old, pos = pos, new
        yield tuple(pos)


def envelope(t, start, peak, end):
    """Unit pulse with independent attack and release. Equal times make hard edges."""
    if not all(map(isfinite, (t, start, peak, end))) or not start <= peak <= end:
        raise ValueError("use finite times with start <= peak <= end")
    if t == peak:
        return 1.0
    if t <= start or t >= end:
        return 0.0
    return smooth(
        (t - start) / (peak - start) if t < peak else (end - t) / (end - peak)
    )
