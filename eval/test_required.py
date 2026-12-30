"""The guard must detect recent probes even if their file has other coverage."""

import unittest
from unittest.mock import patch
import run


class Required(unittest.TestCase):
    def test_complete_or_removed(self):
        cases, atoms, _ = run.catalog()
        ids = run.read(run.HERE / "required.json")
        self.assertIn("crossing.silhouette", ids["auto"])
        self.assertIn("ensemble.owner", ids["review_ids"])
        tests = {k: dict(ok=True, file="assets/crossing.py") for k in ids["auto"]}
        with patch.object(run, "check", return_value=tests):
            self.assertFalse(run.evaluate(run.HERE.parent, cases, atoms)["removed"])
            tests.pop("crossing.silhouette")
            del atoms["ensemble.owner"]
            result = run.evaluate(run.HERE.parent, cases, atoms)
            self.assertEqual(
                result["removed"], ["crossing.silhouette", "ensemble.owner"]
            )
            self.assertFalse(result["auto_ok"])
