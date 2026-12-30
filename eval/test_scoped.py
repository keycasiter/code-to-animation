"""CLI scope is for inspection only. All examples use deliberate test doubles."""

from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import run


class StyleCoverage(unittest.TestCase):
    def test_brief_and_revision_trials(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "pair"
            cli = ["run.py", "prepare", "--base", str(run.HERE.parent), "--out", str(dest)]
            with patch("sys.argv", cli), redirect_stdout(io.StringIO()):
                self.assertEqual(run.main(), 0)
            briefs = run.read(dest / "briefs.json")
            required = {
                "brief": {"core.brief", "shot.choice", "shot.preview"},
                "directed": {"shot.fidelity", "shot.prompt", "shot.revise"},
                "proposal": {
                    "core.proposal", "plan.concept", "plan.storyboard",
                    "plan.continuity", "plan.review",
                },
                "confirm": {
                    "core.confirm", "plan.visible", "plan.reply", "shot.preview_scope",
                },
                "patch": {"plan.adapt"},
            }
            cases, _, _ = run.catalog()
            for key in required:
                self.assertIn(key, briefs.keys())
                self.assertNotIn(cases[key][1], briefs[key])
            for side in ("base", "candidate"):
                runs = run.read(dest / (side + ".json"))["runs"]
                for key, ids in required.items():
                    for trial in run.TRIALS:
                        for review in runs[f"{key}.{trial}"]["reviews"]:
                            self.assertTrue(ids <= review["scores"].keys())
                            self.assertNotIn("preference", review)

    def test_prepare_style_pairs(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "pair"
            cli = ["run.py", "prepare", "--base", str(run.HERE.parent), "--out", str(dest)]
            with patch("sys.argv", cli), redirect_stdout(io.StringIO()):
                self.assertEqual(run.main(), 0)
            self.assertIn("style", run.read(dest / "briefs.json"))
            for side in ("base", "candidate"):
                runs = run.read(dest / (side + ".json"))["runs"]
                for trial in run.TRIALS:
                    reviews = runs["style." + trial]["reviews"]
                    self.assertEqual(len(reviews), 2)
                    for review in reviews:
                        self.assertTrue(
                            {"shot.style_transfer", "shot.layer_scope"} <= review["scores"].keys()
                        )
                        if side == "candidate":
                            self.assertIn("preference", review)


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
