"""Independent decoded controls for cyclic cuts and sparse contact effects."""

import json
import subprocess
import sys
import wave


def sequence_checks(root, d, command, eq):
    motion = "scripts/motion_review.py"
    trace = "scripts/trace_review.py"

    def clip(name, levels, audio=None):
        path = d / (name + ".mkv")
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-s",
            "64x36",
            "-pix_fmt",
            "rgb24",
            "-framerate",
            "24",
            "-i",
            "-",
        ]
        if audio:
            args += ["-i", str(audio), "-c:a", "pcm_s16le"]
        subprocess.run(
            args + ["-c:v", "ffv1", str(path)],
            input=b"".join(bytes([c, c, c]) * 64 * 36 for c in levels),
            check=True,
            timeout=30,
        )
        return path

    def report(file, *args):
        r = command(sys.executable, "-B", root / file, *args)
        if r.returncode:
            return None
        return json.loads(r.stdout)

    def rejects(file, text, *args):
        r = command(sys.executable, "-B", root / file, *args)
        return r.returncode == 2 and text in r.stderr.decode()

    def check(key, file, loc, desc, actual, expected):
        eq("sequence." + key, file, str(loc), desc, actual, expected)

    steady = clip("steady", [0, 64, 128, 192, 128, 64])
    raw = report(motion, steady, "--color")
    check(
        "scale",
        motion,
        121,
        "全屏灰阶变化的 RGB 全局与局部差一致",
        bool(
            raw
            and raw["peaks"]
            and all(abs(p["delta"] - p["local"]) < 0.01 for p in raw["peaks"])
        ),
        True,
    )

    for name, seq, condition in [
        ("normal", steady, lambda r: 0.95 <= r <= 1.05),
        ("repeat", clip("repeat", [0, 64, 128, 192, 128, 64, 0]), lambda r: r == 0),
        ("cut", clip("cut", [0, 20, 40, 60, 80, 100]), lambda r: r > 4),
        ("static", clip("static", [100] * 6), lambda r: r is None),
    ]:
        data = report(motion, seq, "--color", "--loop")
        check(
            name,
            motion,
            165,
            "接缝基准 " + name,
            bool(data and condition(data["loop"]["ratio"])),
            True,
        )
    short = clip("short", [0, 64])
    check(
        "short",
        motion,
        165,
        "拒绝只有两个采样点",
        rejects(motion, "at least three frames", short, "--loop"),
        True,
    )

    pcm = bytearray(48000 * 2)
    for sample in [2000, 12000, 26000, 40000, 42500]:
        pcm[2 * sample : 2 * sample + 40] = b"\x00\x40" * 20
    wav = d / "isolated.wav"
    with wave.open(str(wav), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(pcm)
    path = clip("events", [0] * 24, wav)

    def measure(*frames, window=85):
        return report(
            trace,
            "--video",
            path,
            "--events",
            *map(str, frames),
            "--window-ms",
            str(window),
        )

    measured = measure(6, 12, 17, 21, window=75)
    rows = measured["events"] if measured else []
    for i, (name, goal, valid) in enumerate(
        [
            ("aligned", "实际对齐", lambda row: abs(row["offset_ms"]) < 2),
            ("late", "第二次迟到一帧", lambda row: abs(row["offset_ms"] - 41.67) < 2),
            (
                "silent",
                "空窗口不挪用其他起音",
                lambda row: row["offset_ms"] is None and not row["candidates_s"],
            ),
            (
                "ambiguous",
                "多个起音保留歧义",
                lambda row: row["offset_ms"] is None and len(row["candidates_s"]) == 2,
            ),
        ]
    ):
        check(name, trace, 75, goal, len(rows) == 4 and valid(rows[i]), True)
    check(
        "extra",
        trace,
        75,
        "保留未匹配起音",
        len(measured["unmatched_s"]) if measured else -1,
        1,
    )
    for key, frames, message in [
        ("overlap", (5, 6), "non-overlapping"),
        ("order", (12, 6), "ordered unique"),
        ("duplicate", (6, 6), "ordered unique"),
        ("outside", (24,), "outside decoded video"),
    ]:
        check(
            key,
            trace,
            75,
            "拒绝非法窗口 " + key,
            rejects(
                trace,
                message,
                "--video",
                path,
                "--events",
                *map(str, frames),
                "--window-ms",
                "85",
            ),
            True,
        )

    # The same decoded pulse is 125 ms early relative to f9 and on time at f6.
    single = d / "single.wav"
    with wave.open(str(single), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"\0\0" * 12000 + b"\0\x40" * 20 + b"\0\0" * 35980)
    cue = clip("single", [0] * 6 + [255] * 18, single)
    for key, source, frame, window, error, offset in [
        ("pass", cue, 6, 150, None, 0.0),
        ("early", cue, 9, 150, "offset", -125.0),
        ("late", cue, 3, 150, "offset", 125.0),
        ("missing", cue, 18, 100, "missing", None),
        ("ambiguous", path, 21, 75, "ambiguous", None),
        ("extra", path, 6, 75, "unmatched", 0.0),
    ]:
        r = command(sys.executable, "-B", root / trace, "--video", source,
                    "--events", str(frame), "--window-ms", str(window),
                    "--max-offset-ms", "41.667")
        result = json.loads(r.stdout) if r.stdout else {}
        events = result.get("events", [{}])
        check("gate." + key, trace, "188-197", "同步验收 " + key,
              [r.returncode, result.get("status"), events[0].get("error"),
               events[0].get("offset_ms"), bool(result.get("unmatched_s"))],
              [int(bool(error)), "failed" if error else "passed",
               None if error == "unmatched" else error, offset,
               key in {"missing", "ambiguous", "extra"}])
    for value in ("nan", "-1", "151"):
        check("gate.invalid." + value, trace, "223-226", "拒绝无效同步容差 " + value,
              rejects(trace, "--max-offset-ms requires", "--video", cue,
                      "--events", "6", "--window-ms", "150", "--max-offset-ms", value),
              True)
