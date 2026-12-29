"""Synthetic clips only. Validate isolation and evidence binding, never aesthetic merit."""

import tempfile
import unittest
import zipfile
from pathlib import Path

import blind
import first_read
import run


class FirstRead(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for side in ("a", "b"):
            (self.root / (side + ".mp4")).write_bytes(side.encode())
        manifest = self.root / "manifest.json"
        run.dump(
            manifest,
            [
                dict(
                    run="perception.normal",
                    brief="secret",
                    base="a.mp4",
                    candidate="b.mp4",
                )
            ],
        )
        blind.pack(manifest, self.root / "packets")
        first_read.prepare(self.root / "packets", self.root / "fresh")
        self.folder = self.root / "fresh" / "reader-1"
        self.form = self.folder / "observations.json"
        self.dest = self.root / "receipt.json"
        self.data = run.read(self.form)
        self.data["judge"] = "j1"
        for row in self.data["reads"].values():
            row[:] = ["focus", "outcome", "f1"]

    def lock(self):
        import json

        self.form.write_text(json.dumps(self.data))
        first_read.lock(self.folder, self.dest)

    def test_no_leaks(self):
        self.assertNotIn("secret", self.form.read_text())
        self.assertEqual(3, len(list(self.folder.iterdir())))
        self.assertFalse((self.folder / "index.html").exists())

    def test_no_replacement(self):
        self.lock()
        with self.assertRaises(FileExistsError):
            self.lock()

    def test_blank(self):
        next(iter(self.data["reads"].values()))[0] = " "
        with self.assertRaises(ValueError):
            self.lock()

    def test_changed(self):
        next(self.folder.glob("*.mp4")).write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            self.lock()

    def test_binding(self):
        self.lock()
        rec = run.read(self.dest)
        alias = next(iter(rec["reads"]))
        bundle = self.root / "movie.zip"
        with zipfile.ZipFile(bundle, "w") as z:
            z.write(self.root / "packets" / "review-1" / alias, "final.mp4")
        judge = dict(
            first_read=dict(path=self.dest.name, sha256=run.digest(self.dest)),
            clip=alias,
            judge="j1",
        )

        def check():
            run.check_first_read(self.root, dict(path=bundle.name), judge)

        check()
        judge["judge"] = "j2"
        with self.assertRaises(ValueError):
            check()
        judge.update(judge="j1", clip=next(key for key in rec["reads"] if key != alias))
        with self.assertRaises(ValueError):
            check()
        judge["clip"] = alias
        self.dest.write_text("{}")
        with self.assertRaises(ValueError):
            check()

    def test_direction_receipt(self):
        self.lock()
        first = run.read(self.dest)
        alias = next(iter(first["reads"]))
        bundle = self.root / "movie.zip"
        with zipfile.ZipFile(bundle, "w") as z:
            z.write(self.root / "packets" / "review-1" / alias, "final.mp4")

        def check():
            run.check_first_read(
                self.root,
                dict(path=bundle.name),
                dict(
                    first_read=dict(path=self.dest.name, sha256=run.digest(self.dest)),
                    clip=alias,
                    judge="j1",
                ),
                cause=True,
            )

        with self.assertRaises(ValueError):
            check()
        import json

        for value in [" ", "observed contact"]:
            first["reads"][alias]["observation"] = ["focus", "outcome", "f1", value]
            self.dest.write_text(json.dumps(first))
            if value.strip():
                check()
            else:
                with self.assertRaises(ValueError):
                    check()

    def test_direction_form(self):
        packets = self.root / "packets"
        import json

        private = packets / "private.json"
        data = run.read(private)
        for packet in data.values():
            for item in packet["items"].values():
                item["run"] = "direction.normal"
        private.write_text(json.dumps(data))
        out = self.root / "direction"
        first_read.prepare(packets, out)
        self.folder = out / "reader-1"
        self.form = self.folder / "observations.json"
        self.data = run.read(self.form)
        self.data["judge"] = "j1"
        for row in self.data["reads"].values():
            self.assertEqual(len(row), 4)
            row[:] = ["focus", "outcome", "f1"]
        with self.assertRaises(ValueError):
            self.lock()
        for row in self.data["reads"].values():
            row.append("unclear")
        self.lock()
        self.assertIn(
            "first_read",
            run.template("v", "s", run.catalog()[2])["runs"]["direction.normal"][
                "reviews"
            ][0],
        )
