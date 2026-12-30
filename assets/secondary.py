"""Deterministic Z-up cloth, damped surface waves and world cell streaming."""

from math import isfinite, floor, dist
from hashlib import blake2b


def tiles(x, y, size, radius, seed):
    """Stable XY tile seeds; compare successive key sets to load and evict."""
    if (
        not all(map(isfinite, (x, y, size)))
        or size <= 0
        or type(radius) is not int
        or radius < 0
        or not isinstance(seed, (int, str))
    ):
        raise ValueError("invalid tile controls")
    a, b = floor(x / size), floor(y / size)
    return {
        (i, j): int.from_bytes(
            blake2b(f"{seed}:{i}:{j}".encode(), digest_size=8).digest(), "big"
        )
        for i in range(a - radius, a + radius + 1)
        for j in range(b - radius, b + radius + 1)
    }


def waves(width, height, frames, dt, dx, speed, impulses, *, loss=0.027):
    """Finite difference wave height with fixed perimeter. Impulses add displacement at (frame,x,y)."""
    if (
        any(type(v) is not int or v < 1 for v in (width, height, frames))
        or min(width, height) < 3
        or not all(isfinite(v) and v > 0 for v in (dt, dx, speed))
        or not 0 <= loss < 1
    ):
        raise ValueError("invalid grid")
    c = (speed * dt / dx) ** 2
    if 2 * c > 1:
        raise ValueError("CFL bound exceeded; substep")
    hits = {}
    for i, x, y, h in impulses:
        if any(type(v) is not int for v in (i, x, y)) or not (
            0 <= i < frames and 0 < x < width - 1 and 0 < y < height - 1 and isfinite(h)
        ):
            raise ValueError("invalid impact")
        hits.setdefault(i, []).append((x, y, h))
    old = [[0.0] * width for _ in range(height)]
    z = [r[:] for r in old]
    for i in range(frames):
        for x, y, h in hits.get(i, []):
            z[y][x] += h
        yield tuple(tuple(r) for r in z)
        for y in range(1, height - 1):
            row = z[y]
            last = old[y]
            for x in range(1, width - 1):
                lap = row[x - 1] + row[x + 1] + (z[y - 1][x] + z[y + 1][x]) - 4 * row[x]
                last[x] = (2 * row[x] - (1 - loss) * last[x] + c * lap) / (1 + loss)
        old, z = z, old


def fabric(
    cols,
    rows,
    step,
    pins,
    frames,
    fps,
    *,
    wind=(0, 0, -9.81),
    iterations=6,
    substeps=3,
    floor_z=None,
):
    """Hanging XZ grid. Wind is net acceleration or a time → acceleration callback."""
    if (
        any(
            type(n) is not int or n < 1
            for n in (cols, rows, frames, iterations, substeps)
        )
        or min(cols, rows) < 2
        or not all(isfinite(v) and v > 0 for v in (step, fps))
    ):
        raise ValueError("invalid grid")
    pins = set(pins)
    if any(type(i) is not int or not 0 <= i < cols * rows for i in pins) or (
        floor_z is not None and not floor_z <= -(rows - 1) * step
    ):
        raise ValueError("pin or floor outside setup")
    pos = [[x * step, 0.0, -y * step] for y in range(rows) for x in range(cols)]
    prev = [p[:] for p in pos]
    edges = []
    for i, p in enumerate(pos):
        x, y = i % cols, i // cols
        for dx, dy in [(1, 0), (0, 1), (1, 1), (-1, 1)]:
            if 0 <= x + dx < cols and y + dy < rows:
                j = i + dy * cols + dx
                n = (i not in pins) + (j not in pins)
                if n:
                    edges.append((i, j, dist(p, pos[j]), n))
    dt = 1 / (fps * substeps)
    yield tuple(map(tuple, pos))
    for f in range(1, frames):
        for s in range(substeps):
            accel = wind((f - 1) * substeps * dt + s * dt) if callable(wind) else wind
            if len(accel) != 3 or not all(map(isfinite, accel)):
                raise ValueError("need finite acceleration")
            for i, p in enumerate(pos):
                if i not in pins:
                    old = prev[i]
                    prev[i] = p[:]
                    for k in range(3):
                        p[k] += 0.991 * (p[k] - old[k]) + dt * dt * accel[k]
            for _ in range(iterations):
                for i, j, length, n in edges:
                    a, b = pos[i], pos[j]
                    ratio = (1 - length / max(1e-12, dist(a, b))) / n
                    for k in range(3):
                        delta = (b[k] - a[k]) * ratio
                        if i not in pins:
                            a[k] += delta
                        if j not in pins:
                            b[k] -= delta
                if floor_z is not None:
                    for p in pos:
                        p[2] = max(floor_z, p[2])
        yield tuple(map(tuple, pos))
