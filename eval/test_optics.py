import concurrent.futures
import math
from pathlib import Path
import tempfile
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import optics, revisions, meshcheck, shot


class Optics(unittest.TestCase):
    def test_lod(self):
        p = optics.profile([(13, 0), (14, 0), (14, 3), (13, 3)])["points"]
        for tol in [0.05, 0.005]:
            n = optics.segments(14, tol)
            self.assertLessEqual(14 * (1 - math.cos(math.pi / n)), tol)
            v, f = shot.revolve(p, n)

            def split(items):
                return [(x[0], x[i], x[i + 1]) for x in items for i in (1, 2)]

            uv = split(optics.ring_uv(p, n))
            report = meshcheck.audit(v, split(f), uv)
            self.assertFalse(
                any(
                    report[k]
                    for k in [
                        "degenerate",
                        "collapsed_uv",
                        "boundary",
                        "orientation",
                        "nonmanifold",
                    ]
                )
            )
            self.assertEqual(max(q[0] for face in uv for q in face), 1)

    def test_spherical(self):
        for radii in [(58, -54), (55, 52), (-46, 57)]:
            v, f = optics.lens_mesh(19, 10, *radii)
            r = meshcheck.audit(v, f)
            self.assertFalse(
                any(
                    r[k]
                    for k in ["degenerate", "orientation", "boundary", "nonmanifold"]
                )
            )

    def test_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "studio.db"
            graph = {"A": ["lamp"]}
            revisions.publish(db, 0, "A", {"lamp": b"one"}, graph)

            def attempt(name):
                try:
                    return revisions.publish(
                        db, 1, name, {"lamp": name.encode()}, graph
                    )
                except ValueError as e:
                    self.assertIn("stale", str(e))
                    return 0

            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(attempt, ["B", "C"])), [0, 2])
            self.assertEqual(revisions.restore(db, 2, "D", 1), 3)
            self.assertEqual(revisions.read(db, 3)[0], {"lamp": b"one"})
            with sqlite3.connect(db) as con:
                con.execute("UPDATE blobs SET content=?", (b"damage",))
            con.close()
            with self.assertRaises(ValueError):
                revisions.read(db, 3)
