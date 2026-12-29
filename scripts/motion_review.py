#!/usr/bin/env python3
"""Find frame ranges worth watching. No aesthetic verdicts or audio inference."""

import argparse
import heapq
import json
from pathlib import Path
import subprocess
import tempfile


def patterns(shots, frames):
    """Check an optional contiguous primary timeline. Starts are local frames."""
    if not isinstance(shots, list) or not shots:
        raise ValueError("expected a nonempty array of primary shots")
    flags = {}
    cursor = 0
    runs = {}
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict) or set(shot) - {
            "start",
            "end",
            "enter",
            "sfx",
            "starts",
        }:
            raise ValueError(
                f"shot {i}: expected start, end and optional enter, sfx, starts"
            )
        a, b = shot.get("start"), shot.get("end")
        if (
            type(a) is not int
            or type(b) is not int
            or a != cursor
            or not a < b <= frames
        ):
            raise ValueError(
                f"shot {i}: expected [{cursor},end) within {frames} frames"
            )
        cursor = b
        starts = shot.get("starts", [])
        if (
            not isinstance(starts, list)
            or any(type(t) is not int or not 0 <= t < b - a for t in starts)
            or starts != sorted(starts)
        ):
            raise ValueError(f"shot {i}: starts must be ordered local frame indices")
        gaps = {y - x for x, y in zip(starts, starts[1:])}
        if len(starts) >= 4 and len(gaps) == 1 and 0 not in gaps:
            flags.setdefault("linear_stagger", []).append([a, b])
        for field in ("enter", "sfx"):
            if field in shot and (
                not isinstance(shot[field], str) or not shot[field].strip()
            ):
                raise ValueError(f"shot {i}: {field} must be a nonempty tag or omitted")
        for tag, val in (
            ("equal_duration", b - a),
            ("same_entrance", shot.get("enter")),
            ("same_sfx", shot.get("sfx")),
        ):
            prev, first, count = runs.get(tag, (None, a, 0))
            if prev != val:
                first, count = a, 0
            count += 1
            runs[tag] = val, first, count
            if val and count == 3:
                flags.setdefault(tag, []).append([first, b])
            elif val and count > 3:
                flags[tag][-1][1] = b
    if cursor != frames:
        raise ValueError(f"timeline ends at {cursor}, decoded {frames} frames")
    return flags


def inspect(path, still, threshold, color=False, loop=False):
    if not path.is_file():
        raise ValueError("a local video file is required")
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(path.resolve()),
        "-map",
        "0:V:0",
        "-vf",
        "scale=64:36:flags=area,format=" + ("rgb24" if color else "gray"),
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    block = 64 * 36 * (3 if color else 1)

    def differences(a, b):
        diff = [abs(x - y) for x, y in zip(a, b)]
        if color:
            return list(map(max, diff[::3], diff[1::3], diff[2::3]))
        return diff

    n = start = 0
    prev = anchor = None
    first = None
    edge = []
    peaks = []
    holds = []
    with (
        tempfile.TemporaryFile() as log,
        subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as proc,
    ):
        while frame := proc.stdout.read(block):
            if len(frame) != block:
                raise ValueError("incomplete decoded frame")
            if first is None:
                first = frame
            if prev is not None:
                diffs = differences(frame, prev)
                delta = sum(diffs) / len(diffs)
                # A small moving subject may cover only a fraction of the thumbnail.
                local = sum(sorted(diffs)[-24:]) / 24
                if loop:
                    if len(edge) == 6:
                        edge.pop(3)
                    edge.append(delta)
                drift = sum(differences(frame, anchor)) / len(diffs)
                if (
                    delta > threshold
                    or local > 16 * threshold
                    or drift > 1.5 * threshold
                ):
                    if n - start >= still:
                        holds.append([start, n])
                    start = n
                    if delta > threshold or local > 16 * threshold:
                        heapq.heappush(peaks, (delta, -n, local))
                    if len(peaks) > 12:
                        heapq.heappop(peaks)
            if n == start:
                anchor = frame
            prev = frame
            n += 1
        if proc.wait() != 0 or n == 0:
            log.seek(0)
            raise ValueError(
                log.read(600).decode(errors="replace") or "no decoded frames"
            )
    if n - start >= still:
        holds.append([start, n])
    report = dict(
        status="review_only",
        frames=n,
        channels="rgb-max" if color else "gray",
        holds=holds,
        threshold=threshold,
        still=still,
        peaks=[
            dict(frame=-idx, delta=round(v, 4), local=round(local, 4))
            for v, idx, local in sorted(peaks, reverse=True)
        ],
    )

    if loop:
        if n < 3:
            raise ValueError("loop review needs at least three frames")
        delta = differences(first, prev)
        seam = sum(delta) / len(delta)
        from statistics import median

        ref = median(edge)
        report["loop"] = dict(
            pair=[n - 1, 0],
            delta=round(seam, 4),
            neighbors=[round(x, 4) for x in edge],
            ratio=None if ref == 0 else round(seam / ref, 4),
        )
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument(
        "--cues",
        type=Path,
        help="optional JSON primary timeline in decoded frame order",
    )
    cli.add_argument(
        "--still", type=int, default=12, help="minimum low-change run length, in frames"
    )
    cli.add_argument(
        "--threshold",
        type=float,
        default=0.6,
        help="mean absolute luma or max-channel change, 0 to 255",
    )
    cli.add_argument(
        "--color", action="store_true", help="use max RGB difference per pixel"
    )
    cli.add_argument(
        "--loop",
        action="store_true",
        help="compare last-to-first change with adjacent steps",
    )
    args = cli.parse_args()
    if args.still < 2 or not 0 <= args.threshold < 255:
        cli.error("expected --still >= 2 and 0 <= --threshold < 255")
    try:
        report = inspect(args.video, args.still, args.threshold, args.color, args.loop)
        report["patterns"] = (
            patterns(json.loads(args.cues.read_text(encoding="utf8")), report["frames"])
            if args.cues
            else {}
        )
    except (OSError, ValueError) as error:
        cli.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
