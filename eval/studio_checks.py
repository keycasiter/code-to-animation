"""Checks against the requested tree, including a pre-feature checkout."""

import importlib.util
import inspect
import subprocess
import json
from pathlib import Path


def studio_checks(root, eq):
    def module(file):
        nonlocal path
        path = file
        if not (root / path).exists():
            return
        spec = importlib.util.spec_from_file_location(Path(path).stem, root / path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test(name, api, goal, call, want=True):
        fn = getattr(m, api, None)
        try:
            actual = call() if fn else "missing"
        except ValueError:
            actual = "rejected"
        eq(
            "studio." + name,
            path,
            str(inspect.getsourcelines(fn)[1] if fn else 1),
            goal,
            actual,
            want,
        )

    path = "assets/replay.mjs"
    checks = {
        "seek": "任意回放和初态隔离",
        "branch": "记录按帧输入",
        "build": "错版拒收",
        "axis": "非法输入",
        "range": "越界帧",
        "order": "乱序相机键",
        "ease": "中间插值",
        "rate": "拒绝异帧率",
        "reset": "重玩互不污染",
        "mutate": "外部更改录像不影响回放",
    }
    result = {}
    if (root / path).exists():
        result = json.loads(
            subprocess.check_output(
                [
                    "node",
                    str(Path(__file__).with_name("studio_checks.mjs")),
                    str(root / path),
                ]
            )
        )
    for name, goal in checks.items():
        eq(
            "studio." + name,
            path,
            str(result.get(name, [1])[0]),
            goal,
            result.get(name, [1, "missing"])[1],
            True,
        )
    bad = "rejected"
    m = module("assets/dialogue.py")
    test("quiet", "envelope", "纯静音闭口", lambda: m.envelope([0] * 8, 8, 2) == [0, 0])
    test(
        "speech",
        "envelope",
        "语音起落",
        lambda: m.envelope([0] * 4 + [0.3] * 4, 8, 2) == [0, 1],
    )
    test(
        "finite", "envelope", "非法采样", lambda: m.envelope([float("nan")], 1, 1), bad
    )
    test(
        "pan",
        "spatial",
        "远处声压与右侧定位",
        lambda: sum(m.spatial(1, 2)) == 0.5 and m.spatial(1, 2)[0] == 0,
    )
    test(
        "power",
        "spatial",
        "居中等功率",
        lambda: abs(sum(x * x for x in m.spatial(0, 1)) - 1) < 1e-8,
    )
    test("distance", "spatial", "非法距离", lambda: m.spatial(0, -2), bad)
    test(
        "sub",
        "subtitles",
        "非整秒标时",
        lambda: "00:00:00,042 --> 00:00:01,000" in m.subtitles([(1, 24, "乙")], 24, 24),
    )
    test(
        "overlap",
        "subtitles",
        "重叠字幕",
        lambda: m.subtitles([(0, 5, "A"), (4, 8, "B")], 24, 24),
        bad,
    )
    test(
        "past",
        "subtitles",
        "越界字幕",
        lambda: m.subtitles([(0, 25, "A")], 24, 24),
        bad,
    )
    m = module("scripts/exchange.py")
    clip = dict(file="a.wav", source=3, length=5, at=2, frames=8)
    test(
        "layout",
        "layout",
        "源入点与两段空隙",
        lambda: m.layout([clip], 9) == [2, clip, 2],
    )
    for key, value in [("source", 4), ("length", 0), ("at", 5), ("file", "../bad")]:
        test(
            "clip_" + key,
            "layout",
            "错误素材 " + key,
            lambda: m.layout([{**clip, key: value}], 9),
            bad,
        )
    test("double", "layout", "同轨冲突", lambda: m.layout([clip, clip], 20), bad)
    m = module("assets/planar.py")
    quad = [[1, 2], [11, 2], [11, 12], [1, 12]]
    test("quad", "valid", "有效投影", lambda: m.valid(quad, quad, 20, 20))
    test("fold", "valid", "拒绝翻面", lambda: not m.valid(quad, quad[::-1], 20, 20))
    test("tiny", "valid", "坍缩", lambda: not m.valid(quad, [[1, 2]] * 4, 20, 20))
    test("outside", "valid", "出画", lambda: not m.valid(quad, quad, 10, 10))
    m = module("scripts/fieldstudy.py")
    spec = dict(sha256="c" * 64, frames=48, task="What changed?")
    row = dict(
        **spec,
        viewer="K001",
        device="mobile",
        answer="the door opened",
        frame=4,
        completed=True,
    )
    test(
        "empty",
        "collect",
        "空表不计数",
        lambda: m.collect(spec, [])["status"] == "NOT_RUN",
    )
    test("one", "collect", "匿名答卷", lambda: m.collect(spec, [row])["count"] == 1)
    test("duplicate", "collect", "重复受试者", lambda: m.collect(spec, [row, row]), bad)
    for key, value in [
        ("task", "X"),
        ("sha256", "b" * 64),
        ("completed", False),
        ("frame", 48),
        ("device", ""),
        ("answer", " "),
        ("viewer", "name@example.org"),
    ]:
        test(
            "survey_" + key,
            "collect",
            "无效答卷 " + key,
            lambda: m.collect(spec, [{**row, key: value}]),
            bad,
        )
    test(
        "embed",
        "page",
        "问题安全嵌入",
        lambda: "</script><b>" not in m.page({**spec, "task": "</script><b>"}),
    )
