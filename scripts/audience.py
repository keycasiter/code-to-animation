"""Collect time-coded free responses, separate from paired aesthetic preferences."""

import argparse
import json
import hashlib
from pathlib import Path
import subprocess


def summarize(data):
    def field(row, key):
        s = row.get(key) if isinstance(row, dict) else None
        if not isinstance(s, str) or not s.strip():
            raise ValueError(f"missing {key}")
        return s.strip()

    task = field(data, "task")
    n = data.get("frames")
    rows = data.get("responses")
    if type(n) is not int or n < 1 or not isinstance(rows, list):
        raise ValueError("invalid observation file")
    seen = set()
    at = []
    for row in rows:
        viewer = field(row, "viewer")
        field(row, "device")
        field(row, "answer")
        f = row.get("frame")
        if viewer in seen or type(f) is not int or not 0 <= f < n:
            raise ValueError(f"duplicate viewer or invalid frame for {viewer}")
        seen.add(viewer)
        at.append(f)
    return dict(
        task=task,
        count=len(seen),
        frames=sorted(at),
        status="OBSERVATIONS" if at else "NOT_RUN",
    )


def identity(path):
    info = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "csv=p=0",
            str(path.resolve(strict=True)),
        ]
    )
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return {"frames": int(info.strip()), "sha256": h.hexdigest()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("media", type=Path)
    p.add_argument("record", type=Path)
    p.add_argument("--init", metavar="QUESTION")
    args = p.parse_args()
    try:
        stamp = identity(args.media)
        if args.init is not None:
            data = dict(stamp, task=args.init, responses=[])
            result = summarize(data)
            with args.record.open("x", encoding="utf8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            data = json.loads(args.record.read_text(encoding="utf8"))
            if any(data[k] != v for k, v in stamp.items()):
                raise ValueError("media changed")
            result = summarize(data)
        print(json.dumps(result, ensure_ascii=False))
    except (
        KeyError,
        ValueError,
        TypeError,
        OSError,
        subprocess.CalledProcessError,
    ) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
