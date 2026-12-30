"""Side-view blocking. Positive y is down. Coordinates are relative to a translating floor."""

from math import sin, pi, isfinite


def walk(frame, start, stop, x0, x1, steps, lift, half_stance):
    """Return pelvis x, two sole (x, y) offsets from floor origin, two support flags.

    The first foot starts behind. The final swing closes the stance.
    Add the moving floor translation once to both the pelvis and soles.
    """
    if (
        not all(map(isfinite, (frame, start, stop, x0, x1, lift, half_stance)))
        or stop <= start
        or type(steps) is not int
        or steps < 2
        or min(lift, half_stance) < 0
    ):
        raise ValueError(
            "finite ordered times, at least two swings, nonnegative lengths required"
        )
    direction = 1 if x1 >= x0 else -1
    gap = direction * half_stance
    if frame <= start or x0 == x1:
        return x0, ((x0 - gap, 0), (x0 + gap, 0)), (True, True)
    phase = max(0, min(steps, (frame - start) / (stop - start) * steps))
    step = min(int(phase), steps - 1)
    t = phase - step
    u = t * t * (3 - 2 * t)

    def mark(i):
        if i < 0:
            return x0 + gap if i == -1 else x0 - gap
        if i == steps - 1:
            return x1 - gap
        return x0 + (x1 - x0) * (i + 1) / (steps - 1) + gap

    moving = mark(step - 2) * (1 - u) + mark(step) * u
    feet = ((moving, -lift * sin(pi * t) ** 2 if 0 < t < 1 else 0), (mark(step - 1), 0))
    planted = (t == 0 or t == 1, True)
    if step % 2:
        feet, planted = feet[::-1], planted[::-1]
    return (feet[0][0] + feet[1][0]) / 2, feet, planted


def slips(soles, planted, floor, tolerance=0.5):
    """Find drift from the first grounded sample of each support span, in floor space."""
    if (
        not len(soles) == len(planted) == len(floor)
        or not any(planted)
        or not isfinite(tolerance)
        or tolerance < 0
    ):
        raise ValueError("aligned samples, support and nonnegative tolerance required")
    result = []
    anchor = None
    for i, ((x, y), down, (u, v)) in enumerate(zip(soles, planted, floor)):
        if type(down) is not bool or not all(map(isfinite, (x, y, u, v))):
            raise ValueError("invalid foot or ground sample")
        if not down:
            anchor = None
            continue
        p = (x - u, y - v)
        if anchor is None:
            anchor = p
        if (p[0] - anchor[0]) ** 2 + (p[1] - anchor[1]) ** 2 > tolerance**2:
            result.append(i)
    return result


def visible(subject, foreground):
    """Fraction of a same-size, binary one-byte-per-pixel subject remaining after nearer masks."""
    if not isinstance(subject, bytes) or not subject:
        raise ValueError("need a nonempty mask")
    # Collapse nonzero values to one, then union all foreground masks at once.
    bits = bytes([0] + [1] * 255)

    def encode(mask):
        if not isinstance(mask, bytes) or len(mask) != len(subject):
            raise ValueError("use aligned byte masks")
        return int.from_bytes(mask.translate(bits), "little")

    target = encode(subject)
    if not target:
        raise ValueError("subject outside image or empty")
    covered = 0
    for other in foreground:
        covered |= encode(other)
    return (target & ~covered).bit_count() / target.bit_count()


def hidden(ratios, threshold):
    """Return (first hidden frame, first visible frame or None) for each occlusion."""
    if not len(ratios) or not 0 < threshold <= 1:
        raise ValueError("need samples and threshold in (0,1]")
    spans = []
    start = None
    for i, value in enumerate(ratios):
        if not 0 <= value <= 1:
            raise ValueError("invalid visible fraction")
        if value < threshold:
            if start is None:
                start = i
        elif start is not None:
            spans.append((start, i))
            start = None
    if start is not None:
        spans.append((start, None))
    return spans
