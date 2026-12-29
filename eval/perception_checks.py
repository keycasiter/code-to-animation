"""Regression probes for the optional production diagnostics. No subjective scores."""

import importlib.util
from PIL import Image, ImageDraw


def perception_checks(root, folder, eq):
    file = "assets/visual_checks.py"

    def load(name):
        spec = importlib.util.spec_from_file_location(
            name, root / "assets" / (name + ".py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    tool = load("visual_checks") if (root / file).is_file() else None
    plates = load("plates")

    def test(key, section, goal, fn, expected=True):
        try:
            actual = fn() if tool else "missing"
        except (ValueError, TypeError, FileExistsError) as error:
            actual = type(error).__name__
        eq("visual." + key, file, section, goal, actual, expected)

    def draw(f, t, *, level=255, shift=0):
        im = Image.new("RGB", (64, 48))
        ImageDraw.Draw(im).rectangle(
            (10 + shift + f, 10, 28 + shift + f, 28), (level,) * 3
        )
        return im

    def pair():
        return tool.variant_compare(draw, dict(level=255, shift=2), level=80)

    test(
        "one",
        "variant_compare",
        "两侧同帧且保留未改参数",
        lambda: [pair()(3, 0).getpixel((x, 18))[0] for x in (14, 15, 78, 79)],
        [0, 255, 0, 80],
    )
    test(
        "many",
        "variant_compare",
        "拒绝同时改两个因素",
        lambda: tool.variant_compare(draw, dict(level=255, shift=0), level=80, shift=3),
        "ValueError",
    )
    test(
        "same",
        "variant_compare",
        "拒绝假对照",
        lambda: tool.variant_compare(draw, dict(level=255), level=255),
        "ValueError",
    )
    test(
        "bad_frame",
        "variant_compare",
        "拒绝尺寸变化",
        lambda: tool.variant_compare(
            lambda f, t, *, w: Image.new("RGB", (w, 32)), dict(w=12), w=14
        )(0, 0),
        "ValueError",
    )
    test(
        "seek",
        "seek_probe",
        "跳回同帧复现",
        lambda: tool.seek_probe(lambda i: draw(i, 0), 3, 7)["status"],
        "repeatable",
    )
    count = iter(range(6))
    test(
        "leak",
        "seek_probe",
        "检测求值顺序泄漏",
        lambda: tool.seek_probe(lambda i: bytes([next(count)]), 3, 7)["status"],
        "drift",
    )
    test(
        "static",
        "seek_probe",
        "静止输出不能证明运动",
        lambda: tool.seek_probe(lambda i: b"x", 3, 7)["status"],
        "unchanged",
    )
    test(
        "order",
        "seek_probe",
        "拒绝乱序参数",
        lambda: tool.seek_probe(lambda i: b"x", 4, 3),
        "ValueError",
    )
    mask = draw(0, 0).convert("L")
    blank = Image.new("L", mask.size)
    test(
        "occluded",
        "visibility_review",
        "完整遮挡时不报告虚假对比度",
        lambda: tool.visibility_review(draw(0, 0), mask, blank)["gray_gap"],
        None,
    )
    test(
        "contrast",
        "visibility_review",
        "可见边缘对比",
        lambda: tool.visibility_review(draw(0, 0), mask)["gray_gap"],
        255,
    )
    test(
        "partial",
        "visibility_review",
        "部分遮挡保留率",
        lambda: 0
        < tool.visibility_review(draw(0, 0), mask, draw(4, 0).convert("L"), width=32)[
            "visible"
        ]
        < 1,
    )
    test(
        "empty",
        "visibility_review",
        "空主体不可计为可见",
        lambda: tool.visibility_review(draw(0, 0), blank),
        "ValueError",
    )
    test(
        "scale",
        "visibility_review",
        "遮罩尺寸须一致",
        lambda: tool.visibility_review(draw(0, 0), mask.resize((16, 16))),
        "ValueError",
    )

    def activity(lag):
        return tool.motion_competition(
            [
                (
                    f,
                    draw(0, 0, level=255 * (f >= 5)),
                    draw(0, 0, level=255 * (f >= 5 + lag)),
                )
                for f in range(3, 8)
            ]
        )

    test("sync", "motion_competition", "峰值同帧", lambda: activity(0)["common"], [5])
    test("delay", "motion_competition", "峰值错开", lambda: activity(1)["common"], [])
    test(
        "missing",
        "motion_competition",
        "不能跨缺帧算峰值",
        lambda: tool.motion_competition([(f, draw(0, 0), draw(0, 0)) for f in (1, 3)]),
        "ValueError",
    )
    test(
        "flat",
        "motion_competition",
        "静止无峰",
        lambda: tool.motion_competition([(f, draw(0, 0), draw(0, 0)) for f in (1, 2)])[
            "common"
        ],
        [],
    )
    path = folder / "visual.mp4"

    def encoded():
        plates.movie(path, (128, 48), 24, 5, pair())
        proof = tool.shot_proof(path, [0, 2, 4])
        return (
            list(proof) == [0, 2, 4]
            and proof[2].getpixel((20, 20))[0] > 200
            and proof[2].getpixel((84, 20))[0] < 120
        )

    test("decode", "shot_proof", "编码对照后提取三处真实画面", encoded)
    test(
        "tail",
        "shot_proof",
        "拒绝缺尾的证据",
        lambda: tool.shot_proof(path, [1, 5]),
        "ValueError",
    )

    kinetics = load("kinetics")

    def probe(key, func, goal, fn, expected):
        module, name = (
            (kinetics, "kinetics") if func == "envelope" else (tool, "visual_checks")
        )
        method = getattr(module, func, None)
        try:
            actual = fn(method) if method else "missing"
        except ValueError:
            actual = "ValueError"
        eq("direction." + key, f"assets/{name}.py", func, goal, actual, expected)

    def env(key, goal, fn, expected="ValueError"):
        probe(key, "envelope", goal, fn, expected)

    env(
        "extent",
        "起止为零且峰值唯一",
        lambda e: [e(i, 2, 4, 8) for i in (1, 2, 3, 4, 6, 8, 9)],
        [0, 0, 0.5, 1, 0.5, 0, 0],
    )
    env(
        "isolate",
        "峰后变化不影响上升段",
        lambda e: all(e(i, 0, 5, 8) == e(i, 0, 5, 12) for i in range(6))
        and e(7, 0, 5, 8) < e(7, 0, 5, 12),
        True,
    )
    env("instant", "瞬时起落", lambda e: [e(i, 1, 1, 1) for i in (0, 1, 2)], [0, 1, 0])
    env("subframe", "非整数时刻与瞬发", lambda e: e(0.75, 0.5, 0.5, 1), 0.5)
    env("reverse", "拒绝逆序时刻", lambda e: e(0, 0, 4, 3))
    env("invalid", "拒绝非有限值", lambda e: e(float("nan"), 0, 4, 5))

    def windows(key, goal, fn, expected="ValueError"):
        probe(key, "cue_windows", goal, fn, expected)

    def read(w):
        return w(
            (
                (i, dict(a=x, b=y))
                for i, (x, y) in enumerate([(3, 0), (4, 2), (0, 0), (0, 5), (0, 5)], 7)
            ),
            dict(a=3, b=2),
        )

    windows(
        "ranges",
        "独立阈值与重复出现",
        lambda w: read(w)["active"],
        {"a": [(7, 8)], "b": [(8, 8), (10, 11)]},
    )
    windows("gaps", "保留真实断档", lambda w: read(w)["gaps"], [(9, 9)])
    windows("overlap", "同时可见单独标记", lambda w: read(w)["overlaps"], [(8, 8)])
    windows(
        "handoff",
        "相邻接替可无重合",
        lambda w: w([(3, {"a": 1, "b": 0}), (4, {"a": 0, "b": 1})], {"a": 1, "b": 1})[
            "gaps"
        ],
        [],
    )
    windows(
        "absent",
        "整段均无提示",
        lambda w: w([(5, {"a": 0})], {"a": 1}),
        {"active": {"a": []}, "gaps": [(5, 5)], "overlaps": []},
    )
    windows(
        "skip",
        "缺帧不当作提示中断",
        lambda w: w([(i, {"a": 1}) for i in [2, 4]], {"a": 1}),
    )
    windows("unknown", "缺通道不当作不可见", lambda w: w([(3, {"b": 0})], {"a": 1}))
    windows("bad", "拒绝无效观测", lambda w: w([(3, {"a": float("nan")})], {"a": 1}))
    windows("empty", "空序列无证据", lambda w: w([], {"a": 1}))
    windows("threshold", "阈值须为正", lambda w: w([(3, {"a": 1})], {"a": 0}))
