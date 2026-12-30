"""Offline ownership and handoff checks for small trusted project files. No authentication."""

import argparse
import hashlib
import json
from pathlib import Path
import secrets
import time


def snapshot(root, paths):
    result = {}
    for name in paths:
        if (
            not isinstance(name, str)
            or not name
            or Path(name).is_absolute()
            or ".." in Path(name).parts
            or str(Path(name)) != name
            or name in result
        ):
            raise ValueError("expected unique project-relative paths")
        path = root / name
        if not path.is_file() or path.resolve() != root.resolve() / name:
            raise ValueError(f"missing or linked project file {name}")
        result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def freeze(root, locked, owners):
    """Give each writer an exclusive nonempty list, including new files created as stubs."""
    if not isinstance(locked, list) or not isinstance(owners, dict) or not owners:
        raise ValueError("list locked inputs and contributors")
    paths = list(locked)
    for who, files in owners.items():
        if (
            not isinstance(who, str)
            or not who.strip()
            or not isinstance(files, list)
            or not files
        ):
            raise ValueError("empty role or scope")
        paths.extend(files)
    initial = snapshot(root, paths)
    if len({n.casefold() for n in paths}) != len(paths) or len(
        {n.casefold() for n in owners}
    ) != len(owners):
        raise ValueError("ambiguous assignment")
    return dict(id=secrets.token_hex(16), locked=locked, owners=owners, initial=initial)


def state(root, card, who):
    if who not in card["owners"]:
        raise ValueError("unassigned contributor")
    expected = card["initial"]
    locked = card["locked"]
    if snapshot(root, locked) != {k: expected[k] for k in locked}:
        raise ValueError("frozen inputs changed")
    key = hashlib.sha256(json.dumps(card, sort_keys=True).encode()).hexdigest()
    return dict(contract=key, owner=who, files=snapshot(root, card["owners"][who]))


def sign(root, card, who):
    return dict(**state(root, card, who), saved_ns=time.time_ns())


def verify(root, card, receipts):
    if len(receipts) != len(card["owners"]) or {r["owner"] for r in receipts} != set(
        card["owners"]
    ):
        raise ValueError("missing or duplicate contributor")
    for row in receipts:
        if type(row.get("saved_ns")) is not int or row != dict(
            **state(root, card, row["owner"]), saved_ns=row["saved_ns"]
        ):
            raise ValueError("stale contribution")
    return True


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    p = sub.add_parser("freeze")
    p.add_argument("assignment", type=Path)
    p.add_argument("out", type=Path)
    p = sub.add_parser("sign")
    p.add_argument("card", type=Path)
    p.add_argument("owner")
    p.add_argument("out", type=Path)
    p = sub.add_parser("verify")
    p.add_argument("card", type=Path)
    p.add_argument("receipts", nargs="+", type=Path)
    args = cli.parse_args()

    def read(p):
        return json.loads(p.read_text(encoding="utf-8"))

    try:
        root = Path.cwd()
        if args.action == "verify":
            verify(root, read(args.card), list(map(read, args.receipts)))
            print("OK")
        else:
            data = (
                freeze(root, **read(args.assignment))
                if args.action == "freeze"
                else sign(root, read(args.card), args.owner)
            )
            with args.out.open("x", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.error(str(exc))
