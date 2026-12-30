"""Read back an actual PQ ramp and six isolated audio bursts. No display or speaker claims."""

import json
import sys
import subprocess
import tempfile
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import mastering as m


def run(folder):
    def ff(*args, data=None):
        return subprocess.check_output(
            ["ffmpeg", "-v", "error", "-nostdin", *args], input=data
        )

    def stream(file):
        return json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", file]
            )
        )["streams"][0]

    ramp = np.array([0, 1, 10, 100, 160, 400, 700, 1000], dtype=np.float32)
    rgb = np.tile(np.repeat(ramp, 32)[None, :, None], (96, 1, 3)) / 1000
    frame = m.yuv10(rgb, 1000, 4000)
    full = np.tile(rgb, (6, 4, 1))
    plane = np.frombuffer(m.yuv10(full, 1000, 4000), "<u2")[: 576 * 1024].reshape(
        576, 1024
    )
    assert np.array_equal(
        plane, np.tile(np.frombuffer(frame, "<u2")[: 256 * 96].reshape(96, 256), (6, 4))
    )
    for invalid in [full - 1, full[:, :3], full * np.nan]:
        try:
            m.yuv10(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid master was accepted")
    video = folder / "grey.mp4"
    ff(
        "-f",
        "rawvideo",
        "-s",
        "256x96",
        "-pixel_format",
        "yuv420p10le",
        "-i",
        "-",
        "-c:v",
        "libx265",
        "-x265-params",
        "log-level=error:lossless=1:pools=1:colorprim=9:transfer=16:colormatrix=9:range=limited",
        "-color_primaries",
        "bt2020",
        "-color_trc",
        "smpte2084",
        "-colorspace",
        "bt2020nc",
        "-color_range",
        "tv",
        video,
        data=frame,
    )
    v = stream(video)
    assert [
        v[k]
        for k in [
            "color_range",
            "color_space",
            "color_primaries",
            "color_transfer",
            "pix_fmt",
        ]
    ] == ["tv", "bt2020nc", "bt2020", "smpte2084", "yuv420p10le"]
    yuv = np.frombuffer(
        ff("-i", video, "-f", "rawvideo", "-pix_fmt", "yuv420p10le", "-"), "<u2"
    )
    codes = yuv[16:256:32].astype(int)
    # Narrow-range reference codes for ST 2084, independent of the implementation.
    assert (
        np.max(np.abs(codes - np.array([64, 195, 327, 509, 551, 636, 689, 723]))) <= 1
    ), codes
    assert np.all(yuv[96 * 256 :] == 512)
    signal = np.zeros((48000, 6), "<f4")
    for i in range(6):
        signal[8000 * i : 8000 * i + 6000, i] = 0.25 * np.sin(
            np.arange(6000) * 2 * np.pi * (60 if i == 3 else 450) / 48000
        )
    sound = folder / "check.ac3"
    ff(
        "-f",
        "f32le",
        "-ar",
        "48000",
        "-ch_layout",
        "5.1(side)",
        "-i",
        "-",
        "-c:a",
        "ac3",
        "-b:a",
        "640k",
        sound,
        data=signal.tobytes(),
    )
    assert stream(sound)["channel_layout"] == "5.1(side)"
    pcm = np.frombuffer(ff("-i", sound, "-f", "f32le", "-"), "<f4").reshape(-1, 6)
    routing = [
        int(np.argmax(np.sum(pcm[i * 8000 + 1200 : i * 8000 + 5600] ** 2, axis=0)))
        for i in range(6)
    ]
    assert routing == list(range(6))
    return dict(codes=codes.tolist(), routing=routing)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp))))
