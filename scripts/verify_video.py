#!/usr/bin/env python3
"""Verify a local animation export with ffprobe and optional FFmpeg decode."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess


def positive_number(value):
    try:
        number = float(value)
    except ValueError:
        number = 0
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("expected a positive finite number")
    return number


def frame_rate(value):
    try:
        rate = Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("expected a positive rate such as 30 or 30000/1001")
    if rate <= 0:
        raise argparse.ArgumentTypeError("frame rate must be positive")
    return rate


def dimensions(value):
    try:
        width, height = map(int, value.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("expected WIDTHxHEIGHT") from None
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("width and height must be positive")
    return width, height


def run_capture(command, *, strict=False):
    try:
        result = subprocess.run(command, check=True, text=True, capture_output=True)
        if strict and result.stderr.strip():
            raise ValueError(f"{command[0]}: {result.stderr.strip()[-1800:]}")
        return result.stdout
    except FileNotFoundError:
        raise ValueError(f"{command[0]} is not available on PATH") from None
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or f"exit status {exc.returncode}"
        raise ValueError(f"{command[0]}: {detail[-1800:]}") from None


def reported_duration(value):
    try:
        return positive_number(value or "")
    except argparse.ArgumentTypeError:
        return None


def read_frames(path, stream_index):
    output = run_capture([
        "ffprobe", "-v", "error", "-select_streams", str(stream_index),
        "-show_frames", "-show_entries", "frame=pts,duration,pkt_duration", "-of", "json",
        str(path),
    ], strict=True)
    return json.loads(output).get("frames", [])


def cadence_error(frames, fps, time_base):
    if len(frames) < 2:
        return "frame cadence: at least two decoded frames are needed"
    try:
        ticks_per_frame = 1 / (fps * frame_rate(time_base or ""))
    except argparse.ArgumentTypeError:
        return "frame cadence: video stream time base is unavailable"
    if ticks_per_frame < 1:
        return "frame cadence: video time base is too coarse for the requested fps"

    min_step, max_step = math.floor(ticks_per_frame), math.ceil(ticks_per_frame)
    start = previous = None
    for index, frame in enumerate(frames):
        try:
            pts = int(frame["pts"])
        except (KeyError, TypeError, ValueError):
            return f"frame cadence: frame {index} has no usable presentation timestamp"
        if start is None:
            start = pts
        else:
            ideal = index * ticks_per_frame
            delta = pts - start
            minimum, maximum = math.floor(ideal), math.ceil(ideal)
            step = pts - previous
            if not min_step <= step <= max_step:
                return f"frame cadence: frame {index} follows after {step} ticks, expected {min_step}..{max_step}"
            if not minimum <= delta <= maximum:
                expectation = f"{minimum}..{maximum}" if minimum != maximum else str(minimum)
                return f"frame cadence: frame {index} is at tick {delta}, expected {expectation} after frame 0"
        previous = pts

    last_duration = frames[-1].get("duration") or frames[-1].get("pkt_duration")
    if last_duration not in (None, 0, "0", "N/A"):
        if not min_step <= int(last_duration) <= max_step:
            return f"frame cadence: final frame has a duration of {last_duration} ticks, expected {ticks_per_frame}"
    return None


def verify(args):
    path = args.path.resolve()
    actual = {"path": str(path)}
    errors = []
    if not path.is_file():
        return actual, ["a local video file is required"]

    try:
        metadata = json.loads(
            run_capture(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)])
        )
        streams = metadata.get("streams", [])
        video = next(
            (
                stream for stream in streams
                if stream.get("codec_type") == "video"
                and not stream.get("disposition", {}).get("attached_pic")
            ),
            None,
        )
        if video is None:
            return actual, ["no video stream was found"]

        audio_count = sum(stream.get("codec_type") == "audio" for stream in streams)
        actual_size = (video.get("width"), video.get("height"))
        video_duration = reported_duration(video.get("duration"))
        duration = reported_duration(metadata.get("format", {}).get("duration")) or video_duration
        try:
            rate = frame_rate(video.get("avg_frame_rate") or "")
        except argparse.ArgumentTypeError:
            rate = None

        actual.update(
            size=actual_size,
            average_fps=str(rate) if rate is not None else None,
            duration_seconds=duration,
            video_duration_seconds=video_duration,
            audio_streams=audio_count,
            video_codec=video.get("codec_name"),
            pixel_format=video.get("pix_fmt"),
            decoded=False,
        )
        checks = (
            ("size", args.size, actual_size),
            ("average fps", args.fps, rate),
            ("audio", args.audio, "present" if audio_count else "absent"),
            ("video codec", args.video_codec, actual["video_codec"]),
            ("pixel format", args.pixel_format, actual["pixel_format"]),
        )
        for label, expected, observed in checks:
            if expected is not None and expected != observed:
                errors.append(f"{label}: expected {expected}, got {observed}")

        comparison_rate = args.fps or rate
        default_tolerance = max(0.01, float(1 / comparison_rate)) if comparison_rate else 0.05
        tolerance = args.duration_tolerance or default_tolerance
        duration_checks = (
            ("duration", args.duration, duration),
            ("video duration", args.video_duration, video_duration),
        )
        for label, expected, observed in duration_checks:
            if expected is None:
                continue
            if observed is None:
                errors.append(f"{label}: not reported by ffprobe")
            elif abs(observed - expected) > tolerance + 1e-9:
                errors.append(f"{label}: expected {expected:g}±{tolerance:g}s, got {observed}")

        if args.frames is not None or args.cfr:
            frames = read_frames(path, video["index"])
            actual["frame_count"] = len(frames)
            if args.frames is not None and args.frames != len(frames):
                errors.append(f"frame count: expected {args.frames}, got {len(frames)}")
            if args.cfr:
                problem = cadence_error(frames, args.fps, video.get("time_base"))
                actual["cfr"] = problem is None
                if problem is not None:
                    errors.append(problem)

        if args.decode and not errors:
            run_capture([
                "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                "-map", f"0:{video['index']}", "-map", "0:a?", "-f", "null", "-",
            ])
            actual["decoded"] = True
    except ValueError as exc:
        errors.append(str(exc))
    return actual, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--size", type=dimensions, metavar="WIDTHxHEIGHT")
    parser.add_argument("--fps", type=frame_rate, help="expected average rate, e.g. 30 or 30000/1001")
    parser.add_argument("--duration", type=positive_number, help="expected media duration in seconds")
    parser.add_argument("--video-duration", type=positive_number, help="expected video-stream duration in seconds")
    parser.add_argument("--duration-tolerance", type=positive_number, help="allowed duration error in seconds")
    parser.add_argument("--audio", choices=["present", "absent"], help="expected audio-stream presence")
    parser.add_argument("--video-codec", help="expected ffprobe codec name")
    parser.add_argument("--pixel-format", help="expected ffprobe pixel format")
    parser.add_argument("--frames", type=int, help="expected number of decoded video frames")
    parser.add_argument("--cfr", action="store_true", help="check presentation cadence at the requested --fps")
    parser.add_argument("--decode", action="store_true", help="decode selected video and all audio streams")
    args = parser.parse_args()
    if args.duration_tolerance is not None and args.duration is None and args.video_duration is None:
        parser.error("--duration-tolerance requires --duration or --video-duration")
    if args.frames is not None and args.frames <= 0:
        parser.error("--frames requires a positive integer")
    if args.cfr and args.fps is None:
        parser.error("--cfr requires the target --fps")
    actual, errors = verify(args)
    print(json.dumps({"ok": not errors, "actual": actual, "errors": errors}, ensure_ascii=False, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
