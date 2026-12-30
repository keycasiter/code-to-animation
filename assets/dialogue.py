"""Mono PCM to jaw controls, equal-power stereo and CFR SRT."""

from math import sqrt, isfinite


def envelope(samples, rate, fps, *, floor=0.012, peak=0.18):
    if not (
        type(rate) is type(fps) is int and rate >= fps > 0 and 0 <= floor < peak <= 1
    ):
        raise ValueError("invalid clock or noise gate")
    result = []
    for i in range((len(samples) * fps + rate - 1) // rate):
        chunk = samples[i * rate // fps : (i + 1) * rate // fps]
        energy = sum(float(x) ** 2 for x in chunk) / len(chunk)
        if not isfinite(energy):
            raise ValueError("invalid audio")
        result.append(min(1, max(0, (sqrt(energy) - floor) / (peak - floor))))
    return result


def spatial(pan, distance):
    """Position in [-1,1], distance in metres, unity within one metre."""
    if not (-1 <= pan <= 1 and isfinite(distance) and distance > 0):
        raise ValueError("invalid position")
    return tuple(sqrt((1 + s * pan) / 2) / max(1, distance) for s in (-1, 1))


def subtitles(cues, fps, frames):
    if not (type(fps) is type(frames) is int and 0 < fps <= 1000 and frames > 0):
        raise ValueError("invalid clock")

    def stamp(f):
        s, ms = divmod((2000 * f + fps) // (2 * fps), 1000)
        h, s = divmod(s, 3600)
        return f"{h:02}:{s // 60:02}:{s % 60:02},{ms:03}"

    prev = 0
    out = []
    for i, (a, b, text) in enumerate(cues, 1):
        if not (
            type(a) is type(b) is int
            and prev <= a < b <= frames
            and isinstance(text, str)
            and text.strip()
            and "\n\n" not in text.strip().replace("\r", "")
        ):
            raise ValueError("invalid subtitle")
        out.append(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text.strip()}\n")
        prev = b
    return "\n".join(out)
