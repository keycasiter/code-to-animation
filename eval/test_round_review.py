"""Synthetic votes only test the joint round gate."""

import tempfile
import unittest
from pathlib import Path
import blind
import maturity
from run import dump, read, digest
from round_review import close


class RoundTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = r = Path(tmp.name)
        for n in ("a", "b"):
            (r / (n + ".mp4")).write_bytes(n.encode())
        dump(
            r / "pair.json",
            [dict(run="demo", brief="test", base="a.mp4", candidate="b.mp4")],
        )
        blind.pack(r / "pair.json", r / "blind")
        key = read(r / "blind/private.json")
        e = r / "evidence"
        e.mkdir()
        (e / "demo.txt").write_text("demo")
        card = maturity.freeze(
            {"k": dict(topic="demo", target="test")}, e, ["maker"], round_id="trial"
        )
        dump(r / "card.json", card)
        dump(
            r / "registry.json",
            dict(
                previous=["p"],
                round="trial",
                pair=digest(r / "blind/private.json"),
                card=digest(r / "card.json"),
            ),
        )
        for i, k in enumerate("xyuv"):
            folder = r / "votes" / k
            folder.mkdir(parents=True)
            note = folder / "first.md"
            note.write_text("visible object")
            dump(
                folder / "receipt.json",
                maturity.receipt("trial", "agent-" + k, "none", note, k),
            )
            if i < 2:
                token = list(key)[i]
                vote = dict(
                    judge=k,
                    packet=token,
                    answers={t: ["tie", "f5", "test"] for t in key[token]["items"]},
                )
            else:
                vote = dict(
                    reviewer=k,
                    packet=card["digest"],
                    rows={"k": [2, "demo.txt", "row", "test"]},
                )
            dump(folder / "vote.json", vote)

    def test_valid(self):
        result = close(self.root)
        self.assertEqual(result["maturity"]["covered"], 1)
        self.assertFalse(result["release"])

    def test_missing(self):
        (self.root / "votes/y/first.md").unlink()
        with self.assertRaises(OSError):
            close(self.root)

    def test_wrong_pair(self):
        with (self.root / "blind/private.json").open("a") as f:
            f.write(" ")
        with self.assertRaises(ValueError):
            close(self.root)

    def test_unresolved(self):
        p = self.root / "votes/u/vote.json"
        p.write_text(p.read_text().replace("2,", "5,"))
        with self.assertRaises(ValueError):
            close(self.root)

    def test_wrong_seat(self):
        p = self.root / "votes/y/vote.json"
        p.write_text(p.read_text().replace('"judge": "y"', '"judge": "other"'))
        with self.assertRaises(ValueError):
            close(self.root)
