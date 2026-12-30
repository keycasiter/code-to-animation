"""Plan incremental renders, encode verified PNGs, or time a rough cut from pose stills."""

import argparse
import json
import sys
from pathlib import Path
from PIL import Image

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import plates, reel, inventory  # noqa: E402


def encode(plan, dest, poses=None, wav=None):
    if poses is None:
        paths = plan.paths()
    else:
        if not isinstance(poses, list) or not poses:
            raise ValueError("need pose cues")
        paths = []
        for start, file in poses:
            if (
                type(start) is not int
                or start < len(paths)
                or (not paths and start != 0)
                or start >= len(plan.frames)
            ):
                raise ValueError("strictly increasing cues starting at zero required")
            if paths:
                paths.extend([paths[-1]] * (start - len(paths)))
            paths.append(inventory._item(plan.root, file))
        paths.extend([paths[-1]] * (len(plan.frames) - len(paths)))

    def read(i, t):
        with Image.open(paths[i]) as pic:
            if ("A" in pic.getbands() or "transparency" in pic.info) and pic.convert(
                "RGBA"
            ).getchannel("A").getextrema() != (255, 255):
                raise ValueError("flatten transparent frames before delivery")
            return pic.convert("RGB")

    plates.movie(dest, plan.size, plan.config["fps"], len(paths), read, wav)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("cache", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--poses",
        type=Path,
        help="JSON list of [frame, project-relative image] for animatic only",
    )
    p.add_argument("--wav", type=Path)
    a = p.parse_args()
    if (a.poses or a.wav) and not a.out:
        p.error("supply --out for media output")
    try:
        plan = reel.Reel(
            a.project.parent, json.loads(a.project.read_text(encoding="utf8")), a.cache
        )
        pending = plan.pending()
        if a.out:
            poses = json.loads(a.poses.read_text(encoding="utf8")) if a.poses else None
            encode(plan, a.out, poses, a.wav)
        print(
            json.dumps(
                dict(
                    keys=plan.keys,
                    spans=plan.spans,
                    events=plan.events,
                    pending=pending,
                    mode="animatic" if a.poses else "encode" if a.out else "plan",
                )
            )
        )
    except (OSError, ValueError, KeyError, TypeError) as err:
        p.error(str(err))


if __name__ == "__main__":
    main()
