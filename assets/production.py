"""Shared shot clock, crop feasibility and short-buffer mix checks."""

from fractions import Fraction
from math import ceil, floor, isfinite, gcd


def timeline(shots, events, frames, fps, rate=48000):
    """Contiguous shots and unique events. Event ID -> (shot ID, local frame, sample)."""
    fps = Fraction(str(fps))
    if (
        type(frames) is not int
        or frames <= 0
        or fps <= 0
        or type(rate) is not int
        or rate <= 0
    ):
        raise ValueError("invalid time base")
    shots = list(shots)
    names = set()
    cursor = 0
    for name, a, b in shots:
        if (
            not name
            or name in names
            or type(a) is not int
            or type(b) is not int
            or a != cursor
            or b <= a
        ):
            raise ValueError(f"invalid shot at {cursor}: {name}")
        names.add(name)
        cursor = b
    if cursor != frames:
        raise ValueError("timeline length mismatch")
    output = {}
    for label, frame in events:
        if (
            not label
            or label in output
            or type(frame) is not int
            or not 0 <= frame < frames
        ):
            raise ValueError(f"duplicate or out-of-range event: {label}")
        name, start, _ = next(row for row in shots if row[1] <= frame < row[2])
        output[label] = (name, frame - start, round(frame * rate / fps))
    return output


def crop(size, aspect, boxes, margin=0):
    """Return one integer crop containing all required pixel boxes, or None to recompose."""
    w, h = size
    a, b = aspect
    boxes = list(boxes)
    if (
        not boxes
        or any(type(v) is not int or v <= 0 for v in (w, h, a, b))
        or margin < 0
        or not isfinite(margin)
    ):
        raise ValueError(
            "supply frame, positive aspect ratio, margin and critical regions"
        )
    ratio = gcd(a, b)
    a, b = a // ratio, b // ratio
    scale = min(w // a, h // b)
    cw, ch = scale * a, scale * b
    lx, rx, ly, ry = 0, w - cw, 0, h - ch
    for x, y, u, v in boxes:
        if not 0 <= x < u <= w or not 0 <= y < v <= h:
            raise ValueError("invalid landmark bounds")
        lx = max(lx, ceil(u + margin - cw))
        rx = min(rx, floor(x - margin))
        ly = max(ly, ceil(v + margin - ch))
        ry = min(ry, floor(y - margin))
    if lx > rx or ly > ry:
        return None
    left = min(rx, max(lx, (w - cw) // 2))
    top = min(ry, max(ly, (h - ch) // 2))
    return left, top, left + cw, top + ch


def duck(t, windows, attack, release, gain):
    """Return a linear background gain. Time is in seconds, overlapping dips use minimum."""
    if (
        min(attack, release) <= 0
        or not 0 <= gain <= 1
        or not all(map(isfinite, (t, attack, release)))
    ):
        raise ValueError("positive ramps and normalized gain required")
    amount = 0
    for a, b in windows:
        if not isfinite(a + b) or a >= b:
            raise ValueError("invalid foreground interval")
        amount = max(
            amount, min(1, (t - a + attack) / attack, (b + release - t) / release)
        )
    return 1 - (1 - gain) * amount


def mix(tracks, ceiling=1):
    """Sum equal-length mono float samples without truncation or hidden normalization."""
    tracks = list(tracks)
    if (
        not tracks
        or not len(tracks[0])
        or not 0 < ceiling <= 1
        or len({len(t) for t in tracks}) > 1
    ):
        raise ValueError("expected equal nonempty stems and a normalized peak ceiling")
    result = [sum(row) for row in zip(*tracks)]
    if any(not abs(x) <= ceiling for x in result):
        raise ValueError("non-finite sample or mix above ceiling")
    return result
