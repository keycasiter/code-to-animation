"""Cut a local CFR gameplay recording and link logged events to output frames. Silent cut by design."""

from pathlib import Path
import argparse
import json
import hashlib
import subprocess
import tempfile
from fractions import Fraction


def map_events(count, cuts, events):
    if type(count) is not int or count <= 0 or not cuts or not isinstance(events, dict):
        raise ValueError("CFR frames, cuts and named events required")
    mapped = {}
    cursor = 0
    for start, stop in cuts:
        if (
            type(start) is not int
            or type(stop) is not int
            or not 0 <= start < stop <= count
        ):
            raise ValueError("invalid source range")
        for label, i in events.items():
            if (
                not isinstance(label, str)
                or not label.strip()
                or type(i) is not int
                or not 0 <= i < count
            ):
                raise ValueError("invalid source event")
            if start <= i < stop:
                if label in mapped:
                    raise ValueError("repeated event: " + label)
                mapped[label] = cursor + i - start
        cursor += stop - start
    if events.keys() != mapped.keys():
        raise ValueError(f"missing events: {sorted(events.keys() - mapped.keys())}")
    return mapped


def visible_frames(count, cuts, events, observed):
    """Observed state changes must remain with the action in the same source clip."""
    if not isinstance(observed, dict) or observed.keys() - events.keys():
        raise ValueError("unbound visual observation")
    map_events(count, cuts, events)
    for name, i in observed.items():
        if type(i) is not int or not any(a <= events[name] <= i < b for a, b in cuts):
            raise ValueError(f"event and visible result split or reversed: {name}")
    return map_events(count, cuts, observed)


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for buf in iter(lambda: f.read(1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()


def info(p):
    from verify_video import cadence_error, read_frames

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=index,avg_frame_rate,time_base",
        "-of",
        "json",
        str(p.resolve()),
    ]
    streams = json.loads(subprocess.check_output(cmd))["streams"]
    if not streams:
        raise ValueError("missing video")
    stream = streams[0]
    fps = Fraction(stream["avg_frame_rate"])
    frames = read_frames(p.resolve(), stream["index"])
    err = cadence_error(frames, fps, stream["time_base"])
    if err:
        raise ValueError(err)
    return len(frames), fps


def cut(build, video, log, plan, dest):
    if dest.exists():
        raise ValueError("use a new output directory")
    ids = dict(version=sha(build), capture=sha(video), record=sha(log))
    doc = json.loads(log.read_text(encoding="utf8"))
    if doc["version"] != ids["version"] or any(plan[k] != v for k, v in ids.items()):
        raise ValueError("source mismatch")
    n, fps = info(video)
    events = {}
    labels = {}
    if not isinstance(plan["events"], dict) or not plan["events"]:
        raise ValueError("need event references")
    for label, index in plan["events"].items():
        if type(index) is not int or not 0 <= index < len(doc["timeline"]):
            raise ValueError("bad event reference")
        row = doc["timeline"][index]
        t = Fraction(str(row["s"]))
        if t < 0:
            raise ValueError("negative timestamp")
        events[label] = int(t * fps)
        labels[label] = row["action"]
    cuts = plan["cuts"]
    mapped = map_events(n, cuts, events)
    observed = plan.get("observed", {})
    shown = visible_frames(n, cuts, events, observed)
    length = sum(b - a for a, b in cuts)
    parts = [
        f"[0:v:0]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[s{i}]"
        for i, (a, b) in enumerate(cuts)
    ]
    join = (
        "".join(f"[s{i}]" for i in range(len(parts)))
        + f"concat=n={len(parts)}:v=1:a=0[out]"
    )
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "cut"
        folder.mkdir()
        out = folder / "cut.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(video.resolve()),
                "-filter_complex",
                ";".join(parts + [join]),
                "-map",
                "[out]",
                "-an",
                "-map_metadata",
                "-1",
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ],
            check=True,
        )
        if info(out) != (length, fps):
            raise ValueError("cadence changed")
        if ids != dict(version=sha(build), capture=sha(video), record=sha(log)):
            raise ValueError("source changed")
        report = dict(
            **ids,
            output=sha(out),
            fps=str(fps),
            frames=length,
            cuts=cuts,
            source_frames=events,
            output_frames=mapped,
            observed_source_frames=observed,
            observed_output_frames=shown,
            actions=labels,
            indices=plan["events"],
            audio=False,
        )
        (folder / "events.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8"
        )
        folder.rename(dest)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("build", "video", "log", "plan", "dest"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    try:
        print(
            json.dumps(
                cut(
                    a.build,
                    a.video,
                    a.log,
                    json.loads(a.plan.read_text(encoding="utf8")),
                    a.dest,
                ),
                ensure_ascii=False,
            )
        )
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        subprocess.CalledProcessError,
        ZeroDivisionError,
    ) as exc:
        p.error(str(exc))
