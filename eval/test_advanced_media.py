"""Verify the actual conform CLI, including frame identity, in a fresh directory."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class Conform(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.build = self.root / "build.bin"
        self.build.write_bytes(b"unit-test")
        self.video = self.root / "input.mp4"
        self.log = self.root / "events.json"
        self.plan = self.root / "plan.json"
        self.output = self.root / "out"
        self.log.write_text(
            json.dumps(
                dict(version=digest(self.build), timeline=[dict(s=0.25, action="tap")])
            )
        )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                "32x24",
                "-r",
                "24",
                "-i",
                "-",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(self.video),
            ],
            input=b"".join(bytes([i * 18]) * (32 * 24 * 3) for i in range(12)),
            check=True,
        )
        self.edl = dict(
            version=digest(self.build),
            capture=digest(self.video),
            record=digest(self.log),
            events={"tap": 0},
            observed={"tap": 7},
            cuts=[[4, 9], [0, 4]],
        )

    def invoke(self):
        self.plan.write_text(json.dumps(self.edl))
        script = Path(__file__).resolve().parents[1] / "scripts" / "conform.py"
        return subprocess.run(
            [
                sys.executable,
                "-B",
                script,
                self.build,
                self.video,
                self.log,
                self.plan,
                self.output,
            ],
            capture_output=True,
            timeout=30,
        )

    def test_actual_reordered_pixels(self):
        proc = self.invoke()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads((self.output / "events.json").read_text())
        self.assertEqual(result["output_frames"], {"tap": 2})
        self.assertEqual(result["observed_output_frames"], {"tap": 3})
        movie = self.output / "cut.mp4"
        self.assertEqual(result["output"], digest(movie))
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                movie,
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        self.assertEqual(len(raw), 9 * 32 * 24)
        for i, k in enumerate([4, 5, 6, 7, 8, 0, 1, 2, 3]):
            self.assertLessEqual(abs(raw[i * 32 * 24] - k * 18), 4)
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(result["output"], digest(movie))

    def test_changed_inputs(self):
        for f in (self.build, self.log, self.video):
            old = f.read_bytes()
            f.write_bytes(old + b" ")
            self.assertIn(b"source mismatch", self.invoke().stderr)
            self.assertFalse(self.output.exists())
            f.write_bytes(old)

    def test_cut_before_visible(self):
        self.edl["cuts"] = [[4, 7]]
        self.assertIn(b"split or reversed", self.invoke().stderr)
        self.assertFalse(self.output.exists())
