"""CFR finishing helpers. Linear input primaries are Rec.709 / D65. Speaker order matches 5.1(side)."""

from math import isfinite, pi, sin, cos, sqrt


def _pq(nits):
    x = (nits / 10000) ** (2610 / 16384)
    numerator = 3424 / 4096 + 2413 / 128 * x
    denominator = 1 + 2392 / 128 * x
    return (numerator / denominator) ** (2523 / 32)


def pq(nits):
    if not 0 <= nits <= 10000:
        raise ValueError("expected display nits in [0,10000]")
    return _pq(nits)


def display(rgb, white=160, peak=1000):
    """Convert scene-linear Rec.709 RGB to display Rec.2020 nits with a ratio-preserving shoulder."""
    import numpy as np

    x = np.asarray(rgb, dtype=np.float32)
    if (
        x.ndim != 3
        or x.shape[2] != 3
        or not np.isfinite(x).all()
        or x.min() < 0
        or not 0 < white < peak <= 10000
    ):
        raise ValueError("expected finite nonnegative scene-linear RGB")
    matrix = np.array(
        [
            [0.627404, 0.329282, 0.043314],
            [0.069097, 0.919540, 0.011363],
            [0.016391, 0.088013, 0.895596],
        ],
        dtype=np.float32,
    )
    result = (x @ matrix.T) * white
    if not np.isfinite(result).all():
        raise ValueError("input overflow")
    high = np.max(result, axis=-1, keepdims=True)
    span = peak - white
    mapped = white - span * np.expm1(-np.maximum(high - white, 0) / span)
    return result * np.minimum(1, mapped / np.maximum(high, white))


def yuv10(rgb, white=160, peak=1000):
    """One little-endian limited-range yuv420p10le frame. Tone map in linear light before PQ."""
    import numpy as np

    image = _pq(display(rgb, white, peak))
    h, w, _ = image.shape
    if w % 2 or h % 2:
        raise ValueError("4:2:0 requires even size")
    r, g, b = np.moveaxis(image, -1, 0)
    y = 0.2627 * r + 0.6780 * g + 0.0593 * b

    def pack(plane, low, high):
        if plane.min() < low - 0.01 or plane.max() > high + 0.01:
            raise ValueError("outside legal range")
        return np.rint(plane).astype("<u2").tobytes()

    def chroma(diff):
        return pack(
            512 + 896 * diff.reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3)), 64, 960
        )

    return (
        pack(64 + 876 * y, 64, 940)
        + chroma((b - y) / 1.8814)
        + chroma((r - y) / 1.4746)
    )


def pan(angle):
    """Azimuth in degrees, clockwise from center. No synthetic bass in the LFE."""
    if not isfinite(angle):
        raise ValueError("finite bearing required")
    a = (angle + 110) % 360 - 110
    arc = [(-110, 4), (-30, 0), (0, 2), (30, 1), (110, 5), (250, 4)]
    gains = [0.0] * 6
    for (start, i), (end, j) in zip(arc, arc[1:]):
        if start <= a < end:
            t = pi / 2 * (a - start) / (end - start)
            gains[i], gains[j] = cos(t), sin(t)
            return tuple(gains)
    raise ValueError("invalid bearing")


def fold(row):
    """Unnormalised Lo/Ro. Leave headroom and check encoded peaks."""
    if len(row) != 6 or not all(map(isfinite, row)):
        raise ValueError("six finite channels required")
    lft, rgt, c, _, ls, rs = row
    return lft + (c + ls) / sqrt(2), rgt + (c + rs) / sqrt(2)
