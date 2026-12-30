"""Seekable world-space blocking. Use evaluated contacts for the audit."""

from math import cos, sin, tau, dist, isfinite, exp, sqrt
from .kinetics import smooth
from .performance import _v


def stride(anchor, landing, phase, lift):
    """Swing foot between support positions, zero endpoint velocity. Up is Z."""
    if not isfinite(phase) or not isfinite(lift) or lift < 0:
        raise ValueError("invalid stride")
    u = smooth(phase)
    x, y, z = (a * (1 - u) + b * u for a, b in zip(_v(anchor), _v(landing)))
    return x, y, z + lift * 16 * (u * (1 - u)) ** 2


def pose(keys, time):
    """Independent stop-to-stop translations. Outside the keys hold their endpoints."""
    keys = [(t, _v(p)) for t, p in keys]
    if (
        not keys
        or not isfinite(time)
        or not all(isfinite(t) for t, _ in keys)
        or any(t >= s for (t, _), (s, _) in zip(keys, keys[1:]))
    ):
        raise ValueError("expected strictly ordered 3D poses")
    for (t, a), (s, b) in zip(keys, keys[1:]):
        if time <= s:
            return stride(a, b, (time - t) / (s - t), 0)
    return keys[-1][1]


def follow(targets, fps, hz, damping):
    """Exact underdamped response to piecewise constant targets. Bake once and index."""
    if (
        not all(map(isfinite, (fps, hz, damping)))
        or fps <= 0
        or hz <= 0
        or not 0 < damping < 1
        or not len(targets)
        or not all(map(isfinite, targets))
    ):
        raise ValueError(
            "finite samples, positive time base and 0 < damping < 1 required"
        )
    w = hz * tau
    k = w * damping
    wd = w * sqrt(1 - damping**2)
    c = cos(wd / fps)
    b = sin(wd / fps) / wd
    decay = exp(-k / fps)
    result = [targets[0]]
    v = 0.0
    for goal in targets[1:]:
        d = result[-1] - goal
        result.append(goal + decay * (d * c + (v + k * d) * b))
        v = decay * (v * c - (w * w * d + k * v) * b)
    return result


def handoff(frame, catch, release):
    """(giver engaged, receiver engaged, first contact). Overlap [catch,release)."""
    if (
        any(type(f) is not int or f < 0 for f in (frame, catch, release))
        or catch >= release
    ):
        raise ValueError("a shared grip must last at least one frame")
    return frame < release, frame >= catch, frame == catch


def audit(prop, giver, receiver, catch, release, tolerance, max_step):
    """Both sockets are expected prop origins after applying their local grip offsets."""
    if not (
        0 <= catch < release < len(prop) == len(giver) == len(receiver)
        and isfinite(tolerance)
        and tolerance >= 0
        and isfinite(max_step)
        and max_step > 0
    ):
        raise ValueError("check grip span, evaluated tracks and thresholds")
    out = {"giver": [], "receiver": [], "jump": []}
    for i, (p, a, b) in enumerate(zip(prop, giver, receiver)):
        p, a, b = map(_v, (p, a, b))
        g, r, _ = handoff(i, catch, release)
        if g and dist(a, p) > tolerance:
            out["giver"].append(i)
        if r and dist(b, p) > tolerance:
            out["receiver"].append(i)
        if i and dist(prop[i - 1], p) > max_step:
            out["jump"].append(i)
    return out
