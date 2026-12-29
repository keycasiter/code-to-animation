"""Regression probes for review cues. Synthetic clips are never audience evidence."""

import json
import sys
from fixtures import encode, signal


def motion_checks(root, d, command, eq):
    file = "scripts/motion_review.py"
    tool = root / file

    def run(key, desc, args, expect, get=None):
        if not tool.is_file():
            actual = "missing"
        else:
            out = command(sys.executable, "-B", tool, *args)
            actual = (
                out.returncode
                if not get or out.returncode
                else get(json.loads(out.stdout))
            )
        eq("motion." + key, file, "1", desc, actual, expect)

    cues = d / "cuts.json"
    shots = [
        dict(start=i, end=i + 12, enter="rise", sfx="tick", starts=[0, 2, 4, 6])
        for i in range(0, 48, 12)
    ]
    cues.write_text(json.dumps(shots))
    args = [d / "one.mp4", "--cues", cues, "--still", "8"]
    run("load", "命令可运行", args, 0)
    run("count", "不重复或丢帧", args, 48, lambda o: o["frames"])
    run("peak", "实际画面变化落点", args, 24, lambda o: o["peaks"][0]["frame"])
    run("hold", "静止区间为半开", args, [[0, 24], [24, 48]], lambda o: o["holds"])
    run("signal", "不给成片质量分", args, "review_only", lambda o: o["status"])
    for tag in ["equal_duration", "same_entrance", "same_sfx", "linear_stagger"]:
        run(tag, "重复线索 " + tag, args, True, lambda o: tag in o["patterns"])
    run("pure", "没有时间线时不推断音效", args[:1], {}, lambda o: o["patterns"])
    run(
        "flash",
        "单帧冲突要看到两侧变化",
        [d / "two.mp4"],
        [24, 25],
        lambda o: sorted(i["frame"] for i in o["peaks"][:2]),
    )
    encode(d / "fixed.mp4", (signal(0) for _ in range(12)))
    run(
        "still",
        "静态对照不虚构变化",
        [d / "fixed.mp4", "--still", "10"],
        [[0, 12]],
        lambda o: o["holds"],
    )
    run(
        "short",
        "短片读不到指定长度静止段",
        [d / "fixed.mp4", "--still", "13"],
        [],
        lambda o: o["holds"],
    )

    def dot(i):
        frame = bytearray([16] * (96 * 64 * 3))
        for y in range(4):
            at = ((20 + y) * 96 + 5 + i) * 3
            frame[at : at + 12] = bytes([245] * 12)
        return frame

    encode(d / "dot.mp4", (dot(i) for i in range(20)))
    run(
        "local",
        "小目标在静态底上移动",
        [d / "dot.mp4", "--still", "8"],
        [],
        lambda o: o["holds"],
    )
    encode(d / "drift.mp4", (bytes([30 + i // 3] * 96 * 64 * 3) for i in range(24)))
    run(
        "drift",
        "缓慢漂移与静帧区分",
        [d / "drift.mp4", "--still", "14", "--threshold", "2"],
        [],
        lambda o: o["holds"],
    )
    different = [
        dict(start=0, end=6, starts=[0, 1, 3, 5]),
        dict(start=6, end=31),
        dict(start=31, end=48),
    ]
    cues.write_text(json.dumps(different))
    run("variety", "有差异和未标注的片段不误报", args, {}, lambda o: o["patterns"])
    for tag, value in [
        ("gap", [dict(start=1, end=48)]),
        ("overlap", [dict(start=0, end=8), dict(start=7, end=48)]),
        ("end", [dict(start=0, end=47)]),
        ("bad_start", [dict(start=0, end=48, starts=[48])]),
        ("boolean", [dict(start=False, end=48)]),
        ("type", {"frames": 48}),
    ]:
        cues.write_text(json.dumps(value))
        run(tag, "拒绝非法分镜 " + tag, args, 2)
    run("no_video", "拒绝仅音频", [d / "hit.wav"], 2)
    run("bad_threshold", "静止阈值有效范围", [d / "one.mp4", "--threshold", "nan"], 2)
