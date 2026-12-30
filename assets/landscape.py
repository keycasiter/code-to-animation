"""Deterministic placement and analytic, seekable secondary motion."""

from math import floor, sin, cos, dist, isfinite
from random import Random


def scatter(
    seed,
    count,
    bounds,
    spacing,
    clearings=(),
    *,
    height=None,
    max_slope=None,
    attempts=60,
):
    """XY blue-noise-like rejection sampling. Circular exclusions. Slope is rise/run."""
    x0, y0, x1, y1 = bounds
    zones = list(clearings)
    if not (
        isinstance(seed, (int, str))
        and type(count) is int
        and count >= 0
        and type(attempts) is int
        and attempts > 0
        and spacing > 0
        and x1 > x0
        and y1 > y0
        and all(map(isfinite, (*bounds, spacing)))
        and all(r >= 0 and isfinite(x + y + r) for x, y, r in zones)
    ):
        raise ValueError("invalid region, exclusion, spacing or budget")
    if max_slope is not None and (
        height is None or max_slope < 0 or not isfinite(max_slope)
    ):
        raise ValueError("supply height function and maximum rise/run")
    rng = Random(seed)
    grid = {}
    result = []
    for _ in range(count * attempts):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if any(dist((x, y), (a, b)) < r for a, b, r in zones):
            continue
        i, j = floor(x / spacing), floor(y / spacing)
        if any(
            dist((x, y), p) < spacing
            for a in range(i - 1, i + 2)
            for b in range(j - 1, j + 2)
            for p in grid.get((a, b), ())
        ):
            continue
        if max_slope is not None:
            h = spacing * 0.1
            dx = (height(x + h, y) - height(x - h, y)) / (2 * h)
            dy = (height(x, y + h) - height(x, y - h)) / (2 * h)
            if not isfinite(dx + dy) or dx * dx + dy * dy > max_slope**2:
                continue
        grid.setdefault((i, j), []).append((x, y))
        result.append((x, y))
        if len(result) == count:
            return result
    if count:
        raise ValueError(
            f"placed {len(result)}/{count}, change density, exclusions or budget"
        )
    return result


def wind(x, y, weight, t, *, speed=1, strength=1):
    """Signed bend signal, root weight 0 and tip 1. Shared world-space gust."""
    if not 0 <= weight <= 1 or not all(map(isfinite, (x, y, t, speed, strength))):
        raise ValueError("use a normalized root-to-tip weight and finite inputs")
    p = 0.87 * x + 0.46 * y - speed * t
    return (
        strength
        * weight**2
        * (0.68 * sin(p) + 0.22 * sin(2.1 * p + 0.7 * y) + 0.1 * cos(4.4 * p + 0.8 * x))
    )


def particle(t, birth, life, origin, velocity, *, gravity=9.81, drift=(0, 0, 0)):
    """Constant acceleration: additional XYZ acceleration plus gravity along -Z."""
    if not (
        life > 0
        and len(origin) == len(velocity) == len(drift) == 3
        and all(map(isfinite, (t, birth, life, gravity, *origin, *velocity, *drift)))
    ):
        raise ValueError("invalid particle parameters")
    s = t - birth
    if not 0 <= s < life:
        return None
    return tuple(
        x + v * s + 0.5 * (a - g) * s * s
        for x, v, a, g in zip(origin, velocity, drift, (0, 0, gravity))
    )
