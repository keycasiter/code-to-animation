"""Synthetic records test the gate only. Never use as work evidence."""

import copy
from pathlib import Path
import tempfile
import unittest

import run


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.groups = {"web": ["a", "b"]}
        self.blank = run.template("skill", "rules", self.groups)
        self.a = copy.deepcopy(self.blank)
        for name, r in self.a["runs"].items():
            r.update(model="model", prompt=name, seed="1", environment="env")
            for key in ["input", "artifact"]:
                p = self.folder / (name + key)
                p.write_text(name + key)
                r[key] = {"path": p.name, "sha256": run.digest(p)}
            for i, judge in enumerate(r["reviews"]):
                judge.update(
                    judge=str(i),
                    scores={k: [3, "f0", "observed"] for k in ["a", "b"]},
                    preference=["tie", "f0", "observed"],
                )
        self.b = copy.deepcopy(self.a)
        for name, r in self.b["runs"].items():
            p = self.folder / (name + "base")
            p.write_text(name + "base")
            r["artifact"] = {"path": p.name, "sha256": run.digest(p)}
        self.r = self.a["runs"]["web.normal"]
        self.j = self.r["reviews"][0]

    def compare(self):
        return run.compare(
            self.folder, self.a, self.b, self.blank, self.blank, self.groups
        )

    def blocked(self):
        with self.assertRaises(ValueError):
            self.compare()

    def test_complete(self):
        self.assertTrue(self.compare()["ok"])

    def test_reviewer_pair(self):
        self.j["judge"] = "third"
        self.blocked()

    def test_judge_order(self):
        self.r["reviews"].reverse()
        self.assertTrue(self.compare()["ok"])

    def test_output_is_input(self):
        self.r["artifact"] = self.r["input"]
        self.blocked()

    def test_reused_output(self):
        self.r["artifact"] = self.a["runs"]["web.boundary"]["artifact"]
        self.blocked()

    def test_cross_trial_bundle(self):
        self.r["artifact"] = self.b["runs"]["web.boundary"]["artifact"]
        self.blocked()

    def test_same_bundle(self):
        self.r["artifact"] = self.b["runs"]["web.normal"]["artifact"]
        self.blocked()

    def test_missing_trial(self):
        del self.a["runs"]["web.holdout"]
        self.blocked()

    def test_missing_atom(self):
        del self.j["scores"]["a"]
        self.blocked()

    def test_hash(self):
        (self.folder / "web.normalartifact").write_text("changed")
        self.blocked()

    def test_environment(self):
        self.r["model"] = "other"
        self.blocked()

    def test_skill(self):
        self.a["source"] = "wrong"
        self.blocked()

    def test_suite(self):
        self.a["suite"] = "wrong"
        self.blocked()

    def test_duplicate_judge(self):
        self.j["judge"] = "1"
        self.blocked()

    def test_missing_observation(self):
        self.j["scores"]["b"][2] = ""
        self.blocked()

    def test_bad_score(self):
        self.j["scores"]["a"][0] = True
        self.blocked()

    def test_low(self):
        self.j["scores"]["a"][0] = 2
        self.assertFalse(self.compare()["ok"])

    def test_disagreement(self):
        self.j["scores"]["a"][0] = 1
        self.assertTrue(self.compare()["disagreements"])

    def test_regression_even_when_both_pass(self):
        for j in self.b["runs"]["web.normal"]["reviews"]:
            j["scores"]["a"][0] = 4
        self.assertFalse(self.compare()["ok"])
        self.assertEqual(self.compare()["regressions"][0][0], "a")

    def test_preference(self):
        self.j["preference"][0] = "loss"
        self.assertFalse(self.compare()["ok"])

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            run.unique([("x", 1), ("x", 2)])

    def test_hidden_repetition(self):
        for obj in [self.a, self.b]:
            obj["runs"]["web.holdout"]["input"] = self.r["input"]
        self.blocked()


if __name__ == "__main__":
    unittest.main()
