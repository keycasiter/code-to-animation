"""Blind first impressions. Keep the key and the paired briefs with the organizer."""

import argparse
from pathlib import Path
import secrets
import shutil

from run import digest, dump, nonempty, read, require


def prepare(packets, out):
    packets, out = Path(packets), Path(out)
    data = read(packets / "private.json")
    out.mkdir(exist_ok=False, parents=True)
    mapping = {}
    require(
        len(data) == 2
        and {p["folder"] for p in data.values()} == {"review-1", "review-2"},
        "need two distinct packets",
    )
    for packet in data.values():
        folder = out / ("reader-" + packet["folder"][-1])
        folder.mkdir()
        clips = {}
        order = []
        for item in packet["items"].values():
            for name, stamp in item["media"].items():
                source = packets / packet["folder"] / name
                require(
                    source.resolve().is_relative_to(packets.resolve())
                    and source.suffix == ".mp4"
                    and digest(source) == stamp,
                    "changed or invalid media",
                )
                order.append(
                    (source, stamp, 4 if item["run"].startswith("direction.") else 3)
                )
        secrets.SystemRandom().shuffle(order)
        for n, (path, stamp, fields) in enumerate(order, 1):
            alias = f"{n:03d}-{secrets.token_hex(4)}"
            shutil.copyfile(path, folder / (alias + ".mp4"))
            clips[alias] = dict(sha256=stamp, media=path.name, fields=fields)
        mapping[folder.name] = clips
        dump(
            folder / "observations.json",
            dict(
                judge="", reads={a: [""] * item["fields"] for a, item in clips.items()}
            ),
        )
    dump(out / "private.json", mapping)


def lock(folder, receipt):
    folder = Path(folder)
    data = read(folder / "observations.json")
    rows = data["reads"]
    names = read(folder.parent / "private.json")[folder.name]
    require(
        nonempty(data["judge"]) and names and set(names) == set(rows),
        "incomplete reader",
    )
    reads = {}
    for key, info in names.items():
        text = rows[key]
        require(
            isinstance(text, list)
            and len(text) == info.get("fields", 3)
            and all(map(nonempty, text)),
            "complete all observation fields including cause when requested",
        )
        stamp = digest(folder / (key + ".mp4"))
        require(stamp == info["sha256"], "changed media")
        reads[info["media"]] = dict(sha256=stamp, observation=text)
    dump(Path(receipt), dict(judge=data["judge"].strip(), reads=reads))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "lock"))
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    (prepare if args.action == "prepare" else lock)(args.source, args.dest)
