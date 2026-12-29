"""Prepare two offline, counterbalanced MP4 review packets and decode their ballots."""

import argparse
import json
from pathlib import Path
import secrets
import shutil

from run import digest, dump, nonempty, read, require

HERE = Path(__file__).resolve().parent


def pack(manifest, out):
    rows = read(manifest)
    require(isinstance(rows, list) and rows, "expected non-empty array")
    seen = set()
    for row in rows:
        require(
            all(nonempty(row[k]) for k in ("run", "brief", "base", "candidate")),
            "incomplete pair",
        )
        require(row["run"] not in seen, "duplicate trial")
        seen.add(row["run"])
        for source in ("base", "candidate"):
            p = (manifest.parent / row[source]).resolve()
            require(p.is_file() and p.suffix.lower() == ".mp4", "local MP4 required")
            row[source] = p
    out.mkdir(parents=True, exist_ok=False)
    rng = secrets.SystemRandom()
    rng.shuffle(rows)
    flip = rng.randrange(2)
    key = {}
    for j in range(2):
        folder = out / f"review-{j + 1}"
        folder.mkdir()
        code = secrets.token_hex(12)
        info = {"folder": folder.name, "items": {}}
        key[code] = info
        items = []
        indices = list(range(len(rows)))
        rng.shuffle(indices)
        for i in indices:
            row = rows[i]
            left = "candidate" if (i + j + flip) % 2 else "base"
            trial = secrets.token_hex(8)
            record = dict(
                run=row["run"], side="A" if left == "candidate" else "B", media={}
            )
            info["items"][trial] = record
            items.append(dict(id=trial, brief=row["brief"]))
            for side, source in zip(
                "AB", (left, "candidate" if left == "base" else "base")
            ):
                name = f"{trial}-{side}.mp4"
                src = row[source]
                dest = folder / name
                # Keep original bytes. Reviewer must check metadata and visible credits before packing.
                shutil.copyfile(src, dest)
                record["media"][name] = digest(dest)
        data = json.dumps(dict(packet=code, items=items), ensure_ascii=False).replace(
            "<", "\\u003c"
        )
        html = (
            (HERE / "ballot.html")
            .read_text(encoding="utf8")
            .replace("__PACKET__", data)
        )
        (folder / "index.html").write_text(html, encoding="utf8")
        info["page"] = digest(folder / "index.html")
    dump(out / "private.json", key)


def collect(root, ballots):
    key = read(root / "private.json")
    require(len(key) == 2 and len(ballots) == 2, "need two packets")
    result = {}
    judges = set()
    packets = set()
    for file in ballots:
        ballot = read(file)
        token = ballot["packet"]
        require(token in key and token not in packets, "wrong or duplicate packet")
        packets.add(token)
        packet = key[token]
        folder = root / packet["folder"]
        require(digest(folder / "index.html") == packet["page"], "review page changed")
        require(nonempty(ballot["judge"]), "judge required")
        judge = ballot["judge"].strip()
        require(judge not in judges, "different reviewers required")
        judges.add(judge)
        require(set(ballot["answers"]) == set(packet["items"]), "incomplete ballot")
        for trial, record in packet["items"].items():
            for name, expected in record["media"].items():
                require(digest(folder / name) == expected, "review media changed")
            answer = ballot["answers"][trial]
            require(
                isinstance(answer, list)
                and len(answer) == 3
                and all(map(nonempty, answer)),
                "incomplete observation",
            )
            side, at, reason = answer
            require(side in ("A", "B", "tie"), "invalid choice")
            vote = (
                "tie" if side == "tie" else "win" if side == record["side"] else "loss"
            )
            result.setdefault(record["run"], {})[judge] = [vote, at, reason]
    require(all(len(row) == 2 for row in result.values()), "unpaired answers")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("pack")
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p = sub.add_parser("collect")
    p.add_argument("root", type=Path)
    p.add_argument("ballot", type=Path, nargs=2)
    p.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "pack":
            pack(args.manifest, args.output)
        else:
            dump(args.output, collect(args.root, args.ballot))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
