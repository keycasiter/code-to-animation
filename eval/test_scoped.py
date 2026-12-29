"""CLI scope is for inspection only. All examples use deliberate test doubles."""

from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import run


class ScopeCLI(unittest.TestCase):
    def simulate(self, ok, args):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            for side in ["candidate", "base"]:
                run.dump(
                    d / (side + ".json"),
                    dict(runs={"perception.normal": {}, "route.normal": {}}),
                )
            report = dict(
                auto_ok=True,
                auto={},
                source="current",
                suite="suite",
                release=False,
                failed=[],
            )
            cli = [
                "run.py",
                *args,
                "--base",
                tmp,
                "--evidence",
                tmp,
                "--out",
                str(d / "report.json"),
            ]
            with (
                patch("sys.argv", cli),
                patch.object(run, "check", return_value={}),
                patch.object(run, "evaluate", return_value=report),
                patch.object(run, "compare", return_value=dict(ok=ok)) as compare,
                redirect_stdout(io.StringIO()),
            ):
                status = run.main()
            self.assertEqual(
                list(compare.call_args.args[1]["runs"]), ["perception.normal"]
            )
            self.assertEqual(len(compare.call_args.args[3]["runs"]), 3)
            self.assertFalse(report["release"])
            self.assertEqual(report["scoped_ok"], ok)
            self.assertEqual(status, 0 if ok else 1)

    def test_scoped(self):
        self.simulate(True, ["scoped", "--case", "perception"])

    def test_scoped_failure(self):
        self.simulate(False, ["scoped", "--case", "perception"])

    def test_full_rejects_filter(self):
        with self.assertRaises(ValueError):
            self.simulate(True, ["full", "--case", "perception"])
