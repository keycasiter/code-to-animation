"""Synthetic receipts verify bookkeeping only."""

import tempfile
from pathlib import Path
import unittest
import maturity as m


class Maturity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.e = self.root / "e"
        self.e.mkdir()
        (self.e / "clip.txt").write_text("neutral")
        self.items = {"k": {"topic": "motion", "target": "stable"}}
        self.producers = ["maker"]
        self.card = m.freeze(self.items, self.e, self.producers)
        self.a = self.vote("one", 2)
        self.b = self.vote("two", 3)

    def vote(self, who, score):
        return dict(
            packet=self.card["digest"],
            reviewer=who,
            rows={"k": [score, "clip.txt", "frame 3", "visible"]},
        )

    def check(self, *votes):
        return m.combine(self.card, self.e, list(votes))["items"]["k"]

    def test_conservative(self):
        self.assertEqual(self.check(self.a, self.b)["score"], 2)

    def test_conflict(self):
        self.assertEqual(self.check(self.a, self.vote("b", 5))["state"], "DISPUTED")
        self.assertEqual(
            self.check(self.a, self.vote("b", 5), self.vote("third", 4))["score"], 4
        )

    def test_unknown(self):
        x = self.vote("other", None)
        x["rows"]["k"][1] = ""
        self.assertIsNone(self.check(self.a, x)["score"])

    def test_same(self):
        with self.assertRaises(ValueError):
            self.check(self.a, self.a)

    def test_author(self):
        with self.assertRaises(ValueError):
            self.check(self.vote("maker", 5), self.b)

    def test_missing(self):
        self.b["rows"] = {}
        with self.assertRaises(ValueError):
            self.check(self.a, self.b)

    def test_bad(self):
        for score in (True, 0, 6, 1.5):
            with self.assertRaises(ValueError):
                self.check(self.a, self.vote("other", score))

    def test_mixed(self):
        self.b["packet"] = "other"
        with self.assertRaises(ValueError):
            self.check(self.a, self.b)

    def test_extra(self):
        with self.assertRaises(ValueError):
            self.check(self.a, self.b, self.vote("three", 5))

    def test_wrongfile(self):
        self.a["rows"]["k"][1] = "ghost"
        with self.assertRaises(ValueError):
            self.check(self.a, self.b)

    def test_changed(self):
        (self.e / "clip.txt").write_text("revision")
        with self.assertRaises(ValueError):
            self.check(self.a, self.b)

    def test_tamper(self):
        self.card["items"]["k"]["topic"] = "edited"
        with self.assertRaises(ValueError):
            self.check(self.a, self.b)

    def test_leak(self):
        self.items["k"]["score"] = 5
        with self.assertRaises(ValueError):
            m.freeze(self.items, self.e, self.producers)
