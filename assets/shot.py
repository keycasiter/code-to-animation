"""Optional geometry, staging and isolated mechanical effects. No renderer required."""

from math import acos, cos, exp, isfinite, sin, sqrt, tau
from random import Random


def revolve(profile, segments=96):
    """Lathe a simple closed (radius, z) section, without repeating the first point."""
    points = list(profile)
    if len(points) < 3 or type(segments) is not int or segments < 3:
        raise ValueError("need three or more section points and angular segments")
    pairs = list(zip(points, points[1:] + points[:1]))
    if any(
        r <= 0 or not isfinite(r + z) or (r, z) == (s, h) for (r, z), (s, h) in pairs
    ):
        raise ValueError(
            "finite ring section with positive radii and distinct neighbours required"
        )
    area = sum(r * h - s * z for (r, z), (s, h) in pairs)
    if not area:
        raise ValueError("zero area section")
    if area < 0:
        points.reverse()
    circle = [
        (cos(tau * i / segments), sin(tau * i / segments)) for i in range(segments)
    ]
    vertices = [(r * x, r * y, z) for r, z in points for x, y in circle]
    faces = []
    for j in range(len(points)):
        a, b = j * segments, (j + 1) % len(points) * segments
        for i in range(segments):
            k = (i + 1) % segments
            faces.append((a + i, a + k, b + k, b + i))
    return vertices, faces


def distance(width, fraction, focal_mm, sensor_mm=36):
    """Pinhole distance for a front-parallel width at a single depth, horizontal fit."""
    if fraction > 1 or not all(
        isfinite(x) and x > 0 for x in (width, fraction, focal_mm, sensor_mm)
    ):
        raise ValueError("positive dimensions and frame fraction in (0,1] required")
    return width * focal_mm / (fraction * sensor_mm)


def side(start, end, eye):
    """Signed lateral distance from the directed action axis on the ground plane."""
    (x, y), (u, v), (a, b) = start, end, eye
    length = sqrt((u - x) ** 2 + (v - y) ** 2)
    if not length or not all(map(isfinite, (x, y, u, v, a, b))):
        raise ValueError("finite coordinates and distinct axis endpoints required")
    return ((u - x) * (b - y) - (v - y) * (a - x)) / length


def press(t, start, hit, release, *, hz=4, damping=0.58, hard_stop=False):
    """Actuated travel to a stop, hold, then underdamped free return. Negative = overtravel."""
    if not all(map(isfinite, (t, start, hit, release, hz, damping))) or not (
        start < hit <= release and hz > 0 and 0 < damping < 1
    ):
        raise ValueError("ordered stop times and an underdamped spring required")
    if t < hit:
        return max(0, (t - start) / (hit - start)) ** 2
    if t <= release:
        return 1.0
    phase = tau * hz * (t - release)
    q = sqrt(1 - damping * damping)
    # Stop at the first crossing, including for a seek well past that instant.
    if hard_stop and q * phase >= acos(-damping):
        return 0.0
    return exp(-damping * phase) * (cos(q * phase) + damping / q * sin(q * phase))


def contact(seed, seconds, resonance, *, rate=48000, decay=0.055):
    """Separate dry strike and inharmonic body response. Place both at the contact sample."""
    if not (
        type(rate) is int
        and rate > 0
        and all(map(isfinite, (seconds, resonance, decay)))
        and round(seconds * rate) > 1
        and 0 < resonance * 3.91 < rate / 2
        and decay > 0
    ):
        raise ValueError("positive length, decay and modes below Nyquist required")
    rng = Random(seed)
    dry, body = [], []
    n = round(rate * seconds)
    for i in range(n):
        t = i / rate
        fade = min(1, (n - 1 - i) / max(1, 0.004 * rate))
        dry.append(fade * exp(-t / 0.003) * (rng.uniform(-1, 1) if i else 1))
        phase = tau * resonance * t
        body.append(
            fade
            * sum(
                g * sin(phase * f) * exp(-t * k / decay)
                for f, g, k in ((1, 0.53, 1), (2.36, 0.31, 1.8), (3.91, 0.16, 3))
            )
        )
    return dry, body


def stem(path, samples, events, *, rate=48000):
    """Stereo 16-bit WAV. Events are (start_sample, mono_floats, gain, pan in [-1,1])."""
    from array import array
    from pathlib import Path
    import sys
    import wave

    if type(samples) is not int or samples <= 0 or type(rate) is not int or rate <= 0:
        raise ValueError("positive sample count and rate required")
    mix = array("d", [0.0]) * (samples * 2)
    for start, sound, gain, pan in events:
        if not (
            type(start) is int
            and start >= 0
            and len(sound)
            and start + len(sound) <= samples
            and isfinite(gain)
            and gain >= 0
            and -1 <= pan <= 1
        ):
            raise ValueError("check event length, gain and pan")
        angle = (pan + 1) * tau / 8
        left, right = gain * cos(angle), gain * sin(angle)
        for i, x in enumerate(sound, start):
            mix[2 * i] += x * left
            mix[2 * i + 1] += x * right
    if any(not -1 <= x <= 1 for x in mix):
        raise ValueError("non-finite or clipped mix, check source levels")
    data = array("h", (round(x * 32767) for x in mix))
    if sys.byteorder != "little":
        data.byteswap()
    with Path(path).open("xb") as f, wave.open(f, "wb") as wav:
        wav.setparams((2, 2, rate, 0, "NONE", ""))
        wav.writeframes(data.tobytes())
