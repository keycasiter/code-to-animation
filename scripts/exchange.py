"""Write and verify flat, integer-CFR cut lists with relative media paths."""

from pathlib import Path
import argparse
import json


def layout(clips, frames):
    if type(frames) is not int or frames < 1 or not clips:
        raise ValueError("empty track")
    out = []
    cursor = 0
    for c in clips:
        a, s, n, count = [c[k] for k in ("at", "source", "length", "frames")]
        name = c["file"]
        if not (
            all(type(x) is int for x in [a, s, n, count])
            and 0 <= s < s + n <= count
            and cursor <= a < a + n <= frames
            and isinstance(name, str)
            and name.strip()
            and not any(ch in name for ch in "\\:?#%")
            and all(p not in ("", ".", "..") for p in name.split("/"))
        ):
            raise ValueError("invalid clip or overlap")
        if a > cursor:
            out.append(a - cursor)
        out.append(c)
        cursor = a + n
    if frames > cursor:
        out.append(frames - cursor)
    return out


def available(path, kind, fps):
    """Check decoded counts once per source, using the selected stream's clock."""
    import subprocess
    from fractions import Fraction
    import importlib.util

    selector = {"Video": "v:0", "Audio": "a:0"}[kind]
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            selector,
            "-show_frames",
            "-show_streams",
            "-show_entries",
            "stream=sample_rate,time_base,avg_frame_rate:frame=pts,duration,pkt_duration,nb_samples",
            "-of",
            "json",
            str(path.resolve()),
        ],
        capture_output=True,
        check=True,
    )
    data = json.loads(probe.stdout)
    if probe.stderr or not data.get("streams") or not data.get("frames"):
        raise ValueError("missing or unreadable stream")
    stream = data["streams"][0]
    frames = data["frames"]
    if kind == "Audio":
        return (
            sum(int(f["nb_samples"]) for f in frames)
            * fps
            // int(stream["sample_rate"])
        )
    spec = importlib.util.spec_from_file_location(
        "verify_video", Path(__file__).with_name("verify_video.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if Fraction(stream["avg_frame_rate"]) != fps or module.cadence_error(
        frames, Fraction(fps), stream["time_base"]
    ):
        raise ValueError("wrong frame rate or non-CFR source")
    return len(frames)


def export(plan, dest):
    import opentimelineio as ot
    from urllib.parse import quote

    fps, frames = plan["fps"], plan["frames"]
    if type(fps) is not int or fps <= 0 or not plan["tracks"]:
        raise ValueError("invalid clock or empty project")

    def span(start, n):
        return ot.opentime.TimeRange(
            ot.opentime.RationalTime(start, fps), ot.opentime.RationalTime(n, fps)
        )

    tl = ot.schema.Timeline(name=dest.stem)

    def signature(timeline):
        return [
            (
                track.kind,
                track.name,
                [
                    (
                        item.schema_name(),
                        item.range_in_parent().start_time.value,
                        item.source_range.start_time.value,
                        item.duration().value,
                        item.duration().rate,
                        item.media_reference.target_url
                        if isinstance(item, ot.schema.Clip)
                        else None,
                    )
                    for item in track
                ],
            )
            for track in timeline.tracks
        ]

    measured = {}
    for row in plan["tracks"]:
        if row["kind"] not in ("Audio", "Video"):
            raise ValueError("unknown track kind")
        track = ot.schema.Track(name=row["name"], kind=row["kind"])
        for item in layout(row["clips"], frames):
            if isinstance(item, int):
                track.append(ot.schema.Gap(source_range=span(0, item)))
            else:
                name = item["file"]
                path = (dest.parent / name).resolve(strict=True)
                if not path.is_file() or not path.is_relative_to(dest.parent.resolve()):
                    raise ValueError("missing or external media")
                key = (path, row["kind"])
                if key not in measured:
                    measured[key] = available(*key, fps)
                if item["frames"] > measured[key]:
                    raise ValueError("source shorter than declared")
                ref = ot.schema.ExternalReference(
                    target_url=quote(name), available_range=span(0, item["frames"])
                )
                track.append(
                    ot.schema.Clip(
                        name=name,
                        media_reference=ref,
                        source_range=span(item["source"], item["length"]),
                    )
                )
        tl.tracks.append(track)
    payload = ot.adapters.write_to_string(tl, adapter_name="otio_json")
    copy = ot.adapters.read_from_string(payload, adapter_name="otio_json")
    if signature(tl) != signature(copy) or copy.duration().value != frames:
        raise ValueError("round-trip mismatch")
    with dest.open("x", encoding="utf8") as f:
        f.write(payload)
    return signature(copy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            export(json.loads(args.plan.read_text(encoding="utf8")), args.output)
        )
    )
