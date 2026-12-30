"""Side-view blocking. Positive y is down. Coordinates are relative to a translating floor."""

from math import sin, pi, isfinite, ceil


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


def sprint(frame, start, stop, x0, x1, steps, lift, half_stance):
    """Side-on sprint from rest to rest. Output ((hip_x, dy), feet, support).

    Offsets are relative to standing height on a translating floor, y down.
    Even step counts keep anatomical foot order at the reversed start.
    """
    if (
        type(steps) is not int
        or steps < 4
        or steps % 2
        or not all(map(isfinite, (frame, start, stop, x0, x1, lift, half_stance)))
        or stop <= start
        or x0 == x1
        or lift <= 0
        or half_stance <= 0
    ):
        raise ValueError(
            "use distinct anchors, positive lift/stance and even steps >= 4"
        )
    gap = half_stance if x1 > x0 else -half_stance
    if frame <= start:
        return (x0, 0), ((x0 - gap, 0), (x0 + gap, 0)), (True, True)
    if frame >= stop:
        return (x1, 0), ((x1 + gap, 0), (x1 - gap, 0)), (True, True)

    phase = (frame - start) * steps / (stop - start)

    def centre(t):
        # One stride each of uniform acceleration and braking.
        if t < 1:
            distance = t * t / 2
        elif t > steps - 1:
            distance = steps - 1 - (steps - t) ** 2 / 2
        else:
            distance = t - 0.5
        return x0 + (x1 - x0) * distance / (steps - 1)

    def mark(i):
        if i <= 0:
            return x0 + gap if i == 0 else x0 - gap
        if i >= steps - 1:
            return x1 + gap if i == steps - 1 else x1 - gap
        return centre(i + 0.27)

    def sole(i):
        # Next touchdown for this foot, two strides after its last one.
        i += 2 * max(0, ceil((phase - i) / 2))
        if i > steps:
            return mark(steps - 1), 0
        release = 0 if i == 1 else i - 2 + 0.55
        if phase <= release:
            return mark(i - 2), 0
        if phase == i:
            return mark(i), 0
        t = (phase - release) / (i - release)
        u = t * t * (3 - 2 * t)
        return mark(i - 2) * (1 - u) + mark(i) * u, -lift * sin(pi * t) ** 2

    feet = sole(1), sole(2)
    if phase >= steps - 1:
        depth = 0.65 * lift * sin(pi * (phase - steps + 1)) ** 2
    else:
        # Lower over support, rise during the short flight before touchdown.
        u = phase % 1
        depth = lift * (0.25 if u < 0.5 else -0.36) * sin(2 * pi * u) ** 2
    return (centre(phase), depth), feet, tuple(y == 0 for _, y in feet)
