"""Offline RGB(A) drawing, timed transients and a strict streaming MP4 exit."""

from fractions import Fraction
from math import exp, isfinite
from pathlib import Path
from random import Random
import struct
import subprocess
import tempfile
import wave


def intersects(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def label(draw, text, font, candidates, safe, occupied, fill, pad=3, *, anchor=None):
    """Try actual ink rectangles in caller priority order. Reserve on success."""
    if not text.strip() or pad < 0:
        raise ValueError("empty label or negative padding")
    for x, y in candidates:
        left, t, r, b = draw.textbbox((x, y), text, font=font, anchor=anchor)
        box = (left - pad, t - pad, r + pad, b + pad)
        if (
            safe[0] <= box[0]
            and safe[1] <= box[1]
            and box[2] <= safe[2]
            and box[3] <= safe[3]
            and not any(intersects(box, q) for q in occupied)
        ):
            draw.text((x, y), text, font=font, fill=fill, anchor=anchor)
            occupied.append(box)
            return box
    return None


def composite(base, layer, mask=None):
    """Straight-alpha source over, in the input byte color space."""
    from PIL import Image, ImageChops

    if base.mode != "RGBA" or layer.mode != "RGBA" or layer.size != base.size:
        raise ValueError("matching RGBA layers required")
    if mask is not None:
        if mask.mode != "L" or mask.size != base.size:
            raise ValueError("matching grayscale mask required")
        layer = layer.copy()
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    return Image.alpha_composite(base, layer)


def impacts(path, samples, events, rate=48000):
    """Render mono non-musical noise bursts. Events = (sample, gain, decay_s, seed)."""
    if samples < 1 or rate < 1:
        raise ValueError("positive length and sample rate required")
    mix = [0.0] * samples
    for start, gain, decay, seed in events:
        if (
            not isinstance(start, int)
            or not 0 <= start < samples
            or not 0 < gain <= 1
            or not isfinite(decay)
            or decay <= 0
            or not isinstance(seed, (str, int))
        ):
            raise ValueError("invalid impact")
        rng = Random(seed)
        for i in range(min(samples - start, int(9 * decay * rate) + 1)):
            mix[start + i] += (
                gain * exp(-i / (rate * decay)) * (rng.uniform(-1, 1) if i else 1)
            )
    if max(map(abs, mix)) > 1:
        raise ValueError("mix clips; lower event gains")
    with Path(path).open("xb") as f, wave.open(f, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(b"".join(struct.pack("<h", round(v * 32767)) for v in mix))


def movie(path, size, fps, count, draw_frame, wav=None, crf=17):
    """draw_frame(i, time_as_fraction) returns a ready RGB Pillow image."""
    rate = Fraction(str(fps))
    dest = Path(path)
    if (
        dest.suffix.lower() != ".mp4"
        or rate <= 0
        or count < 1
        or len(size) != 2
        or any(not isinstance(x, int) or x < 2 or x % 2 for x in size)
    ):
        raise ValueError("positive rate, frames and even MP4 size required")
    if dest.exists():
        raise FileExistsError(dest)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{size[0]}x{size[1]}",
        "-framerate",
        str(rate),
        "-i",
        "pipe:0",
    ]
    if wav is not None:
        with wave.open(str(wav), "rb") as w:
            if abs(w.getnframes() - count * w.getframerate() / rate) > 1:
                raise ValueError("PCM length differs by more than one sample")
        cmd += [
            "-i",
            str(Path(wav).resolve()),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:a",
            "aac",
        ]
    else:
        cmd += ["-an"]
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / "clip.mp4"
        cmd += [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(crf),
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            with encoder.stdin as pipe:
                for i in range(count):
                    image = draw_frame(i, i / rate)
                    if image.mode != "RGB" or image.size != tuple(size):
                        raise ValueError(f"frame {i}: expected opaque RGB at {size}")
                    pipe.write(image.tobytes())
            if encoder.wait():
                raise subprocess.CalledProcessError(encoder.returncode, cmd)
        dest.hardlink_to(tmp)
