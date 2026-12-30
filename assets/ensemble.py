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


def leap(frame, times, start, end, height, rise, bend, offset=(0, 0)):
    """Side-on two-foot jump. Return (hip xy, sole midpoint xy, planted).

    Positive y points down. The target is specified at contact. Offset is its
    net translation since contact. Times: prepare, crouch, lift, hit, low, rest.
    Stance and ballistic segments meet at the same hip velocity for fixed floors.
    """
    if (
        len(times) != 6
        or not all(map(isfinite, (*times, frame, height, rise, bend)))
        or any(a >= b for a, b in zip(times, times[1:]))
        or not 0 < bend < height
    ):
        raise ValueError("ordered phases and positive stance above crouch required")
    a, b, c, d, e, g = times
    x0, y0 = point(start)
    x1, y1 = point(end)
    ox, oy = point(offset)
    if 4 * rise <= abs(y1 - y0):
        raise ValueError("need ascent and descent")
    flight = d - c
    # Shift the hips ahead of the toes at lift and brake over the feet at impact.
    # Bound horizontal displacement for short rigs and long leaps.
    limit = height * 0.22 * flight / abs(x1 - x0) if x1 != x0 else flight
    lead = min((c - b) / 2, limit)
    brake = min((e - d) / 2, limit)
    vx = (x1 - x0) / (flight + lead + brake)
    extension = 0.12 * height
    travel = bend + extension

    def ease(t):
        return t * t * (3 - 2 * t)

    def push(t, slope):
        # Zero initial speed, specified terminal speed, no Hermite overshoot.
        return t**slope if slope > 2 else ease(t) - slope * t * t * (1 - t)

    if frame < c:
        if frame < b:
            depth = bend * ease(max(0, (frame - a) / (b - a)))
            hip = (x0, y0 - height + depth)
        else:
            t = (frame - b) / (c - b)
            speed = (4 * rise + y0 - y1) / flight
            hip = (
                x0 + vx * lead * t ** ((c - b) / lead),
                y0 - height + bend - travel * push(t, speed * (c - b) / travel),
            )
        return hip, (x0, y0), True
    if frame <= d:
        t = (frame - c) / flight
        x = x0 + vx * (lead + frame - c)
        arc = 4 * t * (1 - t)
        y = y0 + (y1 - y0) * t - rise * arc
        soles = (x0 + (x1 - x0) * t, y - bend * 0.85 * arc)
        return (x, y - height - extension), soles, frame == c or frame == d
    floor = (x1 + ox, y1 + oy)
    if frame < e:
        t = (e - frame) / (e - d)
        speed = (4 * rise + y1 - y0) / flight
        dx = -vx * brake * t ** ((e - d) / brake)
        depth = bend - travel * push(t, speed * (e - d) / travel)
    else:
        dx = 0
        depth = bend * ease(max(0, (g - frame) / (g - e)))
    return (floor[0] + dx, floor[1] - height + depth), floor, True
