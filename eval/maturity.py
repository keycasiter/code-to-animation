"""Evidence-bound blind maturity ballots. Identity and context separation require an external coordinator."""

import argparse
from pathlib import Path
from statistics import median
from run import read, dump, digest, fingerprint, require, nonempty


def freeze(items, evidence, producers):
    require(
        isinstance(items, dict)
        and items
        and all(
            nonempty(k)
            and isinstance(v, dict)
            and set(v) == {"topic", "target"}
            and all(map(nonempty, v.values()))
            for k, v in items.items()
        ),
        "use neutral topics and targets only",
    )
    require(
        isinstance(producers, list)
        and producers
        and all(nonempty(s) and s == s.strip() for s in producers),
        "name production actors",
    )
    require(
        evidence.is_dir() and not evidence.is_symlink(),
        "expected a local evidence directory",
    )
    files = {}
    for p in evidence.rglob("*"):
        require(not p.is_symlink(), "no symbolic links in evidence")
        if p.is_file():
            files[p.relative_to(evidence).as_posix()] = digest(p)
    require(files, "empty evidence")
    public = dict(items=items, files=files)
    return dict(**public, producers=producers, digest=fingerprint(public))


def combine(card, evidence, votes):
    require(
        card == freeze(card["items"], evidence, card["producers"]), "packet changed"
    )
    require(
        len(votes) in (2, 3),
        "need two independent reviewers, plus arbitration only when required",
    )
    seen = {p.casefold() for p in card["producers"]}
    items = {k: dict(scores=[], score=None, state="NA") for k in card["items"]}

    def accept(ballot, required):
        who = ballot["reviewer"]
        require(
            nonempty(who) and who == who.strip() and who.casefold() not in seen,
            "ineligible or repeated reviewer",
        )
        seen.add(who.casefold())
        require(
            ballot["packet"] == card["digest"]
            and isinstance(ballot["rows"], dict)
            and set(ballot["rows"]) == required,
            "wrong packet or coverage",
        )
        for k, row in ballot["rows"].items():
            require(
                isinstance(row, list) and len(row) == 4 and nonempty(row[3]),
                "missing rationale",
            )
            score, file, at, _ = row
            require(
                isinstance(file, str) and isinstance(at, str),
                "invalid evidence locator",
            )
            if score is not None:
                require(
                    type(score) is int
                    and 1 <= score <= 5
                    and file in card["files"]
                    and nonempty(at),
                    "missing evidence or invalid rating",
                )
            else:
                require(not file or file in card["files"], "unknown evidence")
            items[k]["scores"].append(score)

    for ballot in votes[:2]:
        accept(ballot, set(items))
    disputed = set()
    for k, row in items.items():
        a, b = row["scores"]
        if a is None or b is None:
            continue
        if abs(a - b) > 1:
            disputed.add(k)
            row["state"] = "DISPUTED"
        else:
            row.update(score=min(a, b), state="PAIRED")
    if len(votes) == 3:
        require(disputed, "unexpected arbitration")
        accept(votes[2], disputed)
        for k in disputed:
            row = items[k]
            if None in row["scores"]:
                row["state"] = "NA"
            else:
                row.update(score=median(row["scores"]), state="MEDIAN")
    scores = [r["score"] for r in items.values() if r["score"] is not None]
    return dict(
        packet=card["digest"],
        ballots=[fingerprint(v) for v in votes],
        items=items,
        covered=len(scores),
        total=len(items),
        mean=sum(scores) / len(scores) if scores else None,
        release=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ["freeze", "collect"]:
        p = sub.add_parser(mode)
        p.add_argument("config", type=Path)
        p.add_argument("evidence", type=Path)
        p.add_argument("out", type=Path)
        if mode == "freeze":
            p.add_argument("--producer", action="append", required=True)
        else:
            p.add_argument("votes", type=Path, nargs="+")
    a = parser.parse_args()
    try:
        if a.mode == "freeze":
            result = freeze(read(a.config), a.evidence, a.producer)
        else:
            result = combine(read(a.config), a.evidence, [read(v) for v in a.votes])
        dump(a.out, result)
    except (ValueError, KeyError, TypeError, OSError) as e:
        parser.error(str(e))
