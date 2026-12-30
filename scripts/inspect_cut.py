"""Decode local footage and flag near-black, white or static spans for review."""

import argparse
import json
from pathlib import Path
import subprocess
from contextlib import closing


def scan(frames, hold=12, allowed=(), difference=0.15):
    """Yield frame indices and half-open holds. Compare against anchor to avoid cumulative drift."""
    if type(hold) is not int or hold < 2 or not 0 <= difference < 255:
        raise ValueError("invalid thresholds")
    allowed = list(allowed)
    if any(
        type(a) is not int or type(b) is not int or not 0 <= a < b for a, b in allowed
    ):
        raise ValueError("bad exception range")
    flags = dict(black=[], white=[], still=[])
    start = 0
    ref = None
    count = 0

    def close(i):
        if i - start >= hold:
            flags["still"].append([start, i])

    for i, frame in enumerate(frames):
        count += 1
        if not frame or ref is not None and len(ref) != len(frame):
            raise ValueError("invalid gray frame")
        if any(a <= i < b for a, b in allowed):
            close(i)
            start = i + 1
            ref = None
            continue
        mean = sum(frame) / len(frame)
        if mean <= 3:
            flags["black"].append(i)
        if mean >= 252:
            flags["white"].append(i)
        if ref is None or sum(
            abs(a - b) for a, b in zip(frame, ref)
        ) > difference * len(frame):
            close(i)
            start = i
            ref = frame
    if not count or any(b > count for _, b in allowed):
        raise ValueError("empty video or out-of-range exception")
    close(count)
    return dict(frames=count, **flags)


def decode(path):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(path.resolve(strict=True)),
        "-map",
        "0:v:0",
        "-vf",
        "scale=96:54:flags=area",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        try:
            while data := p.stdout.read(96 * 54):
                if len(data) != 96 * 54:
                    raise ValueError("short video frame")
                yield data
            if p.wait():
                raise ValueError("decode failed")
        finally:
            if p.poll() is None:
                p.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--hold", type=int, default=12)
    parser.add_argument("--difference", type=float, default=0.15)
    parser.add_argument("--allow", nargs=2, type=int, action="append", default=[])
    args = parser.parse_args()
    try:
        with closing(decode(args.file)) as frames:
            result = scan(frames, args.hold, args.allow, args.difference)
    except (OSError, ValueError) as e:
        parser.error(str(e))
    found = any(result[k] for k in ("black", "white", "still"))
    print(
        json.dumps(
            dict(
                result, status="inspect" if found else "no_flags", exceptions=args.allow
            )
        )
    )
    return int(found)


if __name__ == "__main__":
    raise SystemExit(main())
