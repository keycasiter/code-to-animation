"""Build local, non-musical probes for the human review cases."""

import argparse
import subprocess
import wave
from pathlib import Path

PANEL = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<button id="toggle" aria-expanded="false" aria-controls="panel">详情</button>
<section id="panel" hidden><output id="value">就绪</output>
<button id="retry">重试</button></section>
<script>
const button=document.querySelector('#toggle'), box=document.querySelector('#panel');
let latest=0;
window.requestItem=(name,ms,fail=false)=>{
 const id=++latest;
 const show=text=>document.querySelector('#value').textContent=text;
 show('加载中');
 setTimeout(()=>{ if (id===latest) show(fail?'错误':name); },ms);
};
button.onclick=()=>{
 box.hidden=!box.hidden;
 button.setAttribute('aria-expanded',String(!box.hidden));
};
document.querySelector('#retry').onclick=()=>requestItem('成功',300);
</script>
"""


def encode(path, frames, rate=24, audio=None):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-s",
        "96x64",
        "-pix_fmt",
        "rgb24",
        "-framerate",
        str(rate),
        "-i",
        "-",
    ]
    if audio:
        cmd += ["-i", str(audio), "-c:a", "aac"]
    subprocess.run(
        cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        input=b"".join(frames),
        check=True,
        timeout=30,
    )


def signal(i, conflict=False):
    # Two disjoint windows on a dark field. Only the seeded fault lights both.
    left = i < 24 or (conflict and i == 24)
    right = i >= 24
    dark, bright = b"\x10\x10\x10", b"\xf0\xf0\xf0"
    row = dark * 16 + (bright if left else dark) * 24 + dark * 16
    row += (bright if right else dark) * 24 + dark * 16
    return dark * (96 * 20) + row * 24 + dark * (96 * 20)


def build(folder):
    (folder / "panel.html").write_text(PANEL, encoding="utf8")
    with wave.open(str(folder / "hit.wav"), "wb") as wav:
        wav.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        wav.writeframes(b"\0\0" * 24000 + b"\x00\x30" * 96 + b"\0\0" * 23904)
    for j, name in enumerate(("a", "b")):
        # Six binary bars encode the zero-based source index, low bit on left.
        def bar(i, k):
            return bytes((220 if i & (1 << k) else 24, 48 + j * 128, 64)) * 16

        encode(
            folder / f"{name}.mp4",
            (b"".join(bar(i, k) for k in range(6)) * 64 for i in range(48)),
        )
    for bad, name in enumerate(("one", "two")):
        encode(folder / f"{name}.mp4", (signal(i, bad) for i in range(48)))
    (folder / "signal.py").write_text(
        Path(__file__).read_text(encoding="utf8"), encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    dest = parser.parse_args().folder
    dest.mkdir(parents=True, exist_ok=False)
    build(dest)
