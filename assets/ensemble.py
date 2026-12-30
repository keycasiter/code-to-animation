"""Screen-space timing and staging for multiple actors. Positions share a reference frame."""

from math import hypot, isfinite, sqrt


def point(p):
    if len(p) != 2 or not all(map(isfinite, p)):
        raise ValueError("expected finite xy")
    return p


def contact(a, b, radius):
    """Continuous first contact of two disk centres over piecewise-linear samples. Radius is the sum."""
    if not a or len(a) != len(b) or not 0 <= radius < float("inf"):
        raise ValueError("unaligned tracks or negative radius")
    offsets = [(x - u, y - v) for (x, y), (u, v) in zip(map(point, a), map(point, b))]
    for i, (x, y) in enumerate(offsets):
        c = x * x + y * y - radius * radius
        if c <= 0:
            return i
        if i + 1 == len(a):
            break
        u, v = offsets[i + 1]
        dx = u - x
        dy = v - y
        aa = dx * dx + dy * dy
        dot = x * dx + y * dy
        disc = dot * dot - aa * c
        if aa and dot < 0 and disc >= 0:
            t = c / (-dot + sqrt(disc))
            if t <= 1:
                return i + t
    return None


def reflect(velocity, normal, surface=(0, 0), bounce=1):
    """Frictionless impact, outward normal. All velocities have the same units."""
    x, y = point(velocity)
    u, v = point(surface)
    nx, ny = point(normal)
    n = hypot(nx, ny)
    if not n or not 0 <= bounce <= 1:
        raise ValueError("normal and restitution required")
    nx /= n
    ny /= n
    closing = (x - u) * nx + (y - v) * ny
    if closing >= 0:
        raise ValueError("not approaching surface")
    impulse = (1 + bounce) * closing
    return x - impulse * nx, y - impulse * ny


def accent(frame, cue, delay, rise, hold, release):
    """Smooth attack and return. Use independent delays for gaze, pose and secondary motion."""
    if (
        not all(map(isfinite, (frame, cue, delay, rise, hold, release)))
        or min(delay, hold) < 0
        or min(rise, release) <= 0
    ):
        raise ValueError("invalid timing")
    t = frame - cue - delay
    x = max(0, min(1, t / rise, (rise + hold + release - t) / release))
    return x * x * (3 - 2 * x)


def occlusion(region, foreground):
    """Exact union of clipped axis-aligned bounding boxes, not pixel alpha."""

    def box(b):
        if len(b) != 4 or not all(map(isfinite, b)) or b[0] >= b[2] or b[1] >= b[3]:
            raise ValueError("invalid rectangle")
        return b

    left, t, r, b = box(region)
    rects = []
    for x, y, u, v in map(box, foreground):
        x, y, u, v = max(left, x), max(t, y), min(r, u), min(b, v)
        if x < u and y < v:
            rects.append((x, y, u, v))
    edges = sorted({v for x, y, u, w in rects for v in (x, u)})
    area = 0
    for start, end in zip(edges, edges[1:]):
        cursor = t
        for y, v in sorted((y, v) for x, y, u, v in rects if x <= start and end <= u):
            area += (end - start) * max(0, v - max(cursor, y))
            cursor = max(cursor, v)
    return area / ((r - left) * (b - t))


def crossings(a, b):
    """First frame of each confirmed left/right reversal. Ignore temporary ties."""
    if not a or len(a) != len(b):
        raise ValueError("unaligned tracks")
    last = 0
    frames = []
    for i, (x, y) in enumerate(zip(a, b)):
        point((x, y))
        if x == y:
            continue
        side = 1 if x > y else -1
        if last and side != last:
            frames.append(i)
        last = side
    return frames


def settle(frame, release, low, recovered, join, offset):
    """Add a temporary weight response to a shared prop track. Screen Y is down."""
    dx, dy = point(offset)
    if (
        not all(map(isfinite, (frame, release, low, recovered, join)))
        or not release < low < recovered < join
        or dy < 0
    ):
        raise ValueError(
            "ordered release, low, recovery and join required, with nonnegative drop"
        )
    # Stop vertically at the lowest point but keep taking the object horizontally.
    down = accent(frame, release, 0, low - release, 0, recovered - low)
    if frame < recovered:
        mid = (low - release) / (recovered - release)
        u = max(0, (frame - release) / (recovered - release))
        if frame == low:
            t = 0.5
        else:
            t = (1 - mid) * u / ((1 - mid) * u + mid * (1 - u))
        reach = t * t * (3 - 2 * t)
    else:
        u = min(1, (frame - recovered) / (join - recovered))
        reach = 1 - u * u * (3 - 2 * u)
    return dx * reach, dy * down
