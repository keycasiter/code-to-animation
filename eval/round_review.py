"""Close a round only with separate, fresh reviewers and both sets of complete votes."""

import argparse
from pathlib import Path
import blind
import maturity
from run import digest, dump, read, require


def close(root):
    registry = read(root / "registry.json")
    card = read(root / "card.json")
    require(
        registry["card"] == digest(root / "card.json")
        and registry["pair"] == digest(root / "blind/private.json")
        and registry["round"] == card["round"],
        "wrong round or changed packets",
    )
    folder = root / "votes"
    slots = "xyuv" + ("w" if (folder / "w").exists() else "")
    paths = [folder / k / "vote.json" for k in slots]
    votes = list(map(read, paths))
    actors = maturity.verify_round(
        card["round"],
        card["producers"],
        registry["previous"],
        [read(folder / k / "receipt.json") for k in slots],
        [folder / k / "first.md" for k in slots],
        [v["judge"] if i < 2 else v["reviewer"] for i, v in enumerate(votes)],
    )
    result = maturity.combine(card, root / "evidence", votes[2:])
    require(
        not any(v["state"] == "DISPUTED" for v in result["items"].values()),
        "need independent arbitration",
    )
    return dict(
        round=card["round"],
        actors=actors,
        ballots=[digest(p) for p in paths],
        preference=blind.collect(root / "blind", paths[:2]),
        maturity=result,
        release=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        dump(args.out, close(args.root))
    except (OSError, KeyError, ValueError, TypeError) as e:
        parser.error(str(e))
