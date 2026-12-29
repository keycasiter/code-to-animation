"""Round-trip only. Synthetic ballots in temporary directories have no review value."""

import tempfile
from pathlib import Path
import unittest
import blind
from run import dump, read


class PacketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for label in ("old", "new"):
            (self.root / (label + ".mp4")).write_bytes(label.encode())
        rows = [
            dict(
                run=str(i), brief="</script> Test", base="old.mp4", candidate="new.mp4"
            )
            for i in range(3)
        ]
        manifest = self.root / "manifest.json"
        dump(manifest, rows)
        self.pack = self.root / "pack"
        blind.pack(manifest, self.pack)
        self.key = read(self.pack / "private.json")
        self.answers = []
        for i, (token, packet) in enumerate(self.key.items()):
            path = self.root / f"vote{i}.json"
            dump(
                path,
                dict(
                    packet=token,
                    judge=str(i),
                    answers={t: ["A", "frame 5", "Test only"] for t in packet["items"]},
                ),
            )
            self.answers.append(path)

    def test_balance_and_unmask(self):
        results = blind.collect(self.pack, self.answers)
        self.assertEqual(len(results), 3)
        for r in results.values():
            self.assertEqual({s[0] for s in r.values()}, {"win", "loss"})
        for pkt in self.key.values():
            self.assertIn(sum(r["side"] == "A" for r in pkt["items"].values()), (1, 2))
            page = (self.pack / pkt["folder"] / "index.html").read_text()
            self.assertNotIn("old.mp4", page)
            self.assertNotIn("</script> Test", page)
            for trial, record in pkt["items"].items():
                self.assertEqual(
                    (
                        self.pack
                        / pkt["folder"]
                        / (trial + "-" + record["side"] + ".mp4")
                    ).read_bytes(),
                    b"new",
                )

    def test_repeated_packet(self):
        with self.assertRaises(ValueError):
            blind.collect(self.pack, [self.answers[0]] * 2)

    def test_media_drift(self):
        next(self.pack.glob("review-1/*.mp4")).write_bytes(b"substitution")
        with self.assertRaises(ValueError):
            blind.collect(self.pack, self.answers)

    def test_mutated_page(self):
        (self.pack / "review-2" / "index.html").write_text("bad")
        with self.assertRaises(ValueError):
            blind.collect(self.pack, self.answers)

    def test_reject_bad_answers(self):
        for kind in ["missing", "same", "empty", "unknown"]:
            vote = read(self.answers[1])
            row = next(iter(vote["answers"].values()))
            if kind == "missing":
                vote["answers"].popitem()
            if kind == "same":
                vote["judge"] = " 0 "
            if kind == "empty":
                row[1] = " "
            if kind == "unknown":
                row[0] = "win"
            path = self.root / (kind + ".json")
            dump(path, vote)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                blind.collect(self.pack, [self.answers[0], path])
