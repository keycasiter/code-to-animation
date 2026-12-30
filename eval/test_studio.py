"""Exercise media metadata and anonymous collection with real temporary files."""

from pathlib import Path
import importlib.util
import tempfile
import unittest
import wave
import subprocess
import sys
import json

scripts = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location("exchange", scripts / "exchange.py")
exchange = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exchange)


class Studio(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.source = self.dir / "a.wav"
        with wave.open(str(self.source), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", ""))
            w.writeframes(bytes(96000))

    def test_length(self):
        self.assertEqual(exchange.available(self.source, "Audio", 24), 24)

    def test_stream(self):
        with self.assertRaises(ValueError):
            exchange.available(self.source, "Video", 24)

    def test_study(self):
        clip = self.dir / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=64x64:r=24:d=0.5",
                "-c:v",
                "libx264",
                str(clip),
            ],
            check=True,
        )
        self.assertEqual(exchange.available(clip, "Video", 24), 12)
        with self.assertRaises(ValueError):
            exchange.available(clip, "Video", 25)
        cmd = [sys.executable, "-B", str(scripts / "fieldstudy.py"), str(self.dir)]
        empty = json.loads(subprocess.check_output(cmd + ["--init", "one"]))
        self.assertEqual(empty["status"], "NOT_RUN")
        receipt = self.dir / "sample.json"
        row = json.loads((self.dir / "study.json").read_text())
        row.update(
            viewer="TEST", completed=True, answer="synthetic", device="desktop", frame=2
        )
        receipt.write_text(json.dumps(row))
        result = json.loads(subprocess.check_output(cmd + [str(receipt)]))
        self.assertEqual(result["count"], 1)
        self.assertFalse(result["human_verified"])
        (self.dir / "index.html").write_text("different")
        self.assertNotEqual(
            subprocess.run(cmd + [str(receipt)], capture_output=True).returncode, 0
        )
