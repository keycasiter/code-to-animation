"""Optional OTIO consumer check. Isolate one source edit and verify its decoded samples."""

from pathlib import Path
import sys
import wave
import tempfile
import array
from urllib.parse import unquote
import opentimelineio as ot

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import exchange


def run(folder):
    def pcm(file):
        with wave.open(str(file), "wb") as f:
            f.setparams((1, 2, 48000, 0, "NONE", ""))
            f.writeframes(
                array.array("h", (i for i in range(24) for _ in range(2000))).tobytes()
            )

    pcm(folder / "two words.wav")
    clip = dict(file="two words.wav", source=4, at=3, length=6, frames=24)
    plan = dict(
        fps=24,
        frames=16,
        tracks=[
            dict(name=n, kind="Audio", clips=[clip.copy()]) for n in ["guide", "line"]
        ],
    )
    output = folder / "start.otio"
    exchange.export(plan, output)
    # Read the actual file from disk with the receiver's API, then slip one source by two frames.
    tl = ot.adapters.read_from_file(str(output))
    tl.tracks[1][1].source_range = ot.opentime.TimeRange(
        ot.opentime.RationalTime(6, 24), ot.opentime.RationalTime(6, 24)
    )
    edited = folder / "slip.otio"
    ot.adapters.write_to_file(tl, str(edited))
    for index, track in enumerate(ot.adapters.read_from_file(str(edited)).tracks):
        samples = array.array("h")
        for part in track:
            n = int(part.duration().value) * 2000
            if isinstance(part, ot.schema.Gap):
                samples.extend([0] * n)
            else:
                with wave.open(
                    str(folder / unquote(part.media_reference.target_url)), "rb"
                ) as f:
                    f.setpos(int(part.source_range.start_time.value) * 2000)
                    samples.frombytes(f.readframes(n))
        assert (
            list(samples[::2000])
            == [0] * 3 + list(range(4 + 2 * index, 10 + 2 * index)) + [0] * 7
        )
    plan["tracks"][0]["clips"][0].update(source=20, frames=26)
    try:
        exchange.export(plan, folder / "overrun.otio")
    except ValueError as exc:
        assert "source shorter" in str(exc)
    else:
        raise AssertionError("declared source length was trusted")
    print(
        "OTIO",
        ot.__version__,
        "PASS: isolated slip, gaps, decoded source samples and overrun rejection",
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
