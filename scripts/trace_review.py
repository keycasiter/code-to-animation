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


def timings(path, frames, level, window_ms=None, gap_ms=30):
    """Pair isolated onsets to disjoint windows in decoded presentation time."""
    if (
        not path.is_file()
        or not 0 < level < 1
        or not frames
        or any(type(f) is not int or f < 0 for f in frames)
        or frames != sorted(set(frames))
        or not 0 < gap_ms <= 1000
    ):
        raise ValueError("expected ordered unique video frames and valid thresholds")
    if window_ms is None and len(frames) != 1:
        raise ValueError("multiple events need explicit time windows")

    def stamps(stream):
        data = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                stream,
                "-show_entries",
                "frame=best_effort_timestamp_time",
                "-of",
                "json",
                str(path.resolve()),
            ]
        )
        return [
            float(f["best_effort_timestamp_time"]) for f in json.loads(data)["frames"]
        ]

    pts = stamps("V:0")
    if frames[-1] >= len(pts):
        raise ValueError("event outside decoded video")
    targets = [pts[i] for i in frames]
    if window_ms is not None and (
        not isfinite(window_ms)
        or window_ms <= 0
        or any((b - a) * 1000 <= 2 * window_ms for a, b in zip(targets, targets[1:]))
    ):
        raise ValueError("use positive non-overlapping time windows")
    audio = stamps("a:0")
    if not audio:
        raise ValueError("no decoded audio frames")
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
    found = []
    offset = 0
    last = None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        while block := p.stdout.read(8192):
            values = array("h", block)
            if sys.byteorder != "little":
                values.byteswap()
            for i, x in enumerate(values, offset):
                if abs(x) >= level * 32768:
                    if last is None or i - last - 1 >= gap_ms * 48:
                        found.append(audio[0] + i / 48000)
                    last = i
            offset += len(values)
        if p.wait():
            raise ValueError("audio decode failed")

    extra = []
    rows = []
    cursor = 0
    window = window_ms / 1000 if window_ms else float("inf")
    for f, t in zip(frames, targets):
        while cursor < len(found) and found[cursor] < t - window:
            extra.append(found[cursor])
            cursor += 1
        start = cursor
        while cursor < len(found) and found[cursor] <= t + window:
            cursor += 1
        hits = found[start:cursor]
        onset = hits[0] if len(hits) == 1 or (window_ms is None and hits) else None
        rows.append(
            dict(
                frame=f,
                video_s=t,
                onset_s=onset,
                offset_ms=None if onset is None else round((onset - t) * 1000, 3),
                candidates_s=hits,
            )
        )
    return dict(events=rows, unmatched_s=extra + found[cursor:])


def transient(path, frame, level):
    """Legacy first crossing for one isolated transient."""
    result = timings(path, [frame], level)["events"][0]
    result.pop("candidates_s")
    return result


def check_sync(result, limit):
    """Require exactly one isolated onset per declared contact and no extra bursts."""
    result["max_offset_ms"] = limit
    for row in result["events"]:
        if row["onset_s"] is None:
            row["error"] = "ambiguous" if row["candidates_s"] else "missing"
        elif abs(row["offset_ms"]) > limit:
            row["error"] = "offset"
    failed = result["unmatched_s"] or any("error" in row for row in result["events"])
    result["status"] = "failed" if failed else "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--video", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--frame", type=int)
    group.add_argument(
        "--events", type=int, nargs="+", help="zero-based visual contact frames"
    )
    parser.add_argument(
        "--window-ms", type=float, help="event half-width in milliseconds"
    )
    parser.add_argument(
        "--gap-ms", type=float, default=30, help="quiet gap between bursts"
    )
    parser.add_argument("--level", type=float, default=0.12)
    parser.add_argument(
        "--max-offset-ms", type=float,
        help="require one onset per event within this tolerance and no extra onsets",
    )
    args = parser.parse_args()
    if args.events and args.window_ms is None:
        parser.error("--events requires --window-ms")
    if args.max_offset_ms is not None and not (
        args.events and isfinite(args.max_offset_ms) and 0 <= args.max_offset_ms <= args.window_ms
    ):
        parser.error("--max-offset-ms requires --events and a tolerance from 0 to --window-ms")
    if not args.events and (args.window_ms is not None or args.gap_ms != 30):
        parser.error("window and gap require --events")
    if (args.video is None) != (args.frame is None and args.events is None) or not (
        args.trace or args.video
    ):
        parser.error("supply --trace or --video with --frame")
    result = dict(status="review_only")
    try:
        if args.trace:
            obj = json.loads(args.trace.read_text(encoding="utf8"))
            result["trace"] = trace(obj["rows"], obj["safe"])
        if args.events:
            result.update(
                timings(
                    args.video, args.events, args.level, args.window_ms, args.gap_ms
                )
            )
            if args.max_offset_ms is not None:
                check_sync(result, args.max_offset_ms)
        elif args.video:
            result["transient"] = transient(args.video, args.frame, args.level)
        print(json.dumps(result, allow_nan=False))
        return int(result["status"] == "failed")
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
    sys.exit(main())
