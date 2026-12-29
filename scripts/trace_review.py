#!/usr/bin/env python3
"""Review declared screen-space boxes and isolated transient alignment. No perceptual score."""

import argparse
from array import array
from collections import defaultdict
from itertools import combinations
import json
from math import dist, isfinite
from pathlib import Path
import subprocess
import sys


def rect(b):
    if (
        not isinstance(b, list)
        or len(b) != 4
        or not all(type(v) in (float, int) and isfinite(v) for v in b)
        or not (b[0] < b[2] and b[1] < b[3])
    ):
        raise ValueError("expected [left,top,right,bottom] with positive area")
    return b


def trace(rows, safe):
    left, t, r, b = rect(safe)
    frames = defaultdict(dict)
    if not isinstance(rows, list) or not rows:
        raise ValueError("supply at least one box")
    for row in rows:
        f, k = row["frame"], row["id"]
        if (
            type(f) is not int
            or f < 0
            or not isinstance(k, str)
            or not k.strip()
            or k in frames[f]
        ):
            raise ValueError("frame and object id must be unique")
        frames[f][k] = rect(row["box"])
    outside, overlaps, peaks = [], [], {}
    history = {}
    for f in sorted(frames):
        boxes = frames[f]
        for k, (x, y, u, v) in boxes.items():
            if x < left or u > r or y < t or v > b:
                outside.append([f, k])
            p = ((x + u) / 2, (y + v) / 2)
            last, positions = history.get(k, (-1, []))
            if last != f - 1:
                positions = []
            positions = positions[-3:] + [p]
            history[k] = f, positions
            values = positions
            for name in ("speed", "acceleration", "jerk"):
                if len(values) < 2:
                    break
                values = [
                    (c - a, d - bb) for (a, bb), (c, d) in zip(values, values[1:])
                ]
                size = dist(values[-1], (0, 0))
                peak = peaks.setdefault(k, {}).get(name)
                if peak is None or size > peak["value"]:
                    peaks[k][name] = dict(frame=f, value=size)
        for a, c in combinations(boxes, 2):
            x, y, u, v = boxes[a]
            X, Y, U, V = boxes[c]
            area = max(0, min(u, U) - max(x, X)) * max(0, min(v, V) - max(y, Y))
            if area:
                overlaps.append([f, a, c, area])
    return dict(outside=outside, overlaps=overlaps, peaks=peaks)


def transient(path, frame, level):
    """First decoded threshold crossing relative to actual video PTS."""
    if not path.is_file() or frame < 0 or not 0 < level < 1:
        raise ValueError("need a video, nonnegative frame and threshold in (0,1)")

    def first(stream, field, count):
        data = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                stream,
                "-show_entries",
                "frame=" + field,
                "-of",
                "json",
                str(path.resolve()),
            ]
        )
        return float(json.loads(data)["frames"][count][field])

    video = first("V:0", "best_effort_timestamp_time", frame)
    audio = first("a:0", "best_effort_timestamp_time", 0)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(path.resolve()),
        "-map",
        "0:a:0",
        "-ar",
        "48000",
        "-ac",
        "1",
        "-f",
        "s16le",
        "-",
    ]
    onset = None
    offset = 0
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        while block := p.stdout.read(8192):
            if onset is None:
                values = array("h", block)
                if sys.byteorder != "little":
                    values.byteswap()
                onset = next(
                    (
                        audio + (offset + i) / 48000
                        for i, x in enumerate(values)
                        if abs(x) >= level * 32768
                    ),
                    None,
                )
            offset += len(block) // 2
        if p.wait():
            raise ValueError("audio decode failed")
    return dict(
        frame=frame,
        video_s=video,
        onset_s=onset,
        offset_ms=None if onset is None else round((onset - video) * 1000, 3),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--frame", type=int)
    parser.add_argument("--level", type=float, default=0.12)
    args = parser.parse_args()
    if (args.video is None) != (args.frame is None) or not (args.trace or args.video):
        parser.error("supply --trace or --video with --frame")
    result = dict(status="review_only")
    try:
        if args.trace:
            obj = json.loads(args.trace.read_text(encoding="utf8"))
            result["trace"] = trace(obj["rows"], obj["safe"])
        if args.video:
            result["transient"] = transient(args.video, args.frame, args.level)
        print(json.dumps(result, allow_nan=False))
    except (
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        OverflowError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
