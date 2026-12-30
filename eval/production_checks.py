"""Renderer-independent controls. All IDs remain present on the previous package."""

import importlib.util
from pathlib import Path
from math import dist, isclose
import tempfile
import json
import struct


def production_checks(root, eq):
    def module(path):
        if not (root / path).is_file():
            return None
        spec = importlib.util.spec_from_file_location(Path(path).stem, root / path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def check(key, api, goal, fn, expected=True):
        line = getattr(m, api).__code__.co_firstlineno if m else 1
        try:
            observed = fn() if m else "missing"
        except ValueError:
            observed = "rejected"
        eq("production." + key, path, str(line), goal, observed, expected)

    path = "assets/performance.py"
    m = module(path)
    check(
        "length",
        "ik",
        "空间肘关节保持两段长度",
        lambda: all(
            isclose(dist(p, m.ik((0, 0, 0), (1, 1, 0), (0, 0, 1), 1, 1)[0]), 1)
            for p in [(0, 0, 0), (1, 1, 0)]
        ),
    )
    check(
        "pole",
        "ik",
        "换弯曲侧仍可到达",
        lambda: m.ik((0, 0, 0), (1, 1, 0), (0, 0, -1), 1, 1)[0][2] < 0,
    )
    check(
        "reach",
        "ik",
        "不可达不伸长",
        lambda: m.ik((0, 0, 0), (3, 0, 0), (0, 1, 0), 1, 1)[1:]
        == ((2.0, 0.0, 0.0), False),
    )
    check(
        "degenerate",
        "ik",
        "共线弯曲方向须报错",
        lambda: m.ik((0, 0, 0), (1, 0, 0), (2, 0, 0), 1, 1),
        "rejected",
    )
    check(
        "plant",
        "drift",
        "支撑期定位累计脚滑",
        lambda: m.drift([(0, 0, 0), (0.08, 0, 0), (0.16, 0, 0)], 0, 3, 0.1) == [2],
    )
    check(
        "gaze",
        "gaze",
        "眼球转幅受限",
        lambda: isclose(m.gaze((0, 0, 0), (100, -1, 0), 0.4, 0.2)[0], 0.4),
    )
    check(
        "blink",
        "weights",
        "眨眼前后、闭眼与乱序值",
        lambda: [
            m.weights({"lid": [(2, 0), (4, 1), (7, 0)]}, i)["lid"] for i in [7, 4, 1, 4]
        ]
        == [0, 1, 0, 1],
    )
    check(
        "curve",
        "weights",
        "拒绝重复表情时点",
        lambda: m.weights({"a": [(1, 0), (1, 1)]}, 1),
        "rejected",
    )
    check(
        "face",
        "weights",
        "拒绝无对应形态键",
        lambda: m.weights({"a": [(1, 1)]}, 1, available=["b"]),
        "rejected",
    )
    check(
        "inner",
        "ik",
        "内圈不可达也保持骨长",
        lambda: m.ik((0, 0, 0), (0.1, 0, 0), (0, 1, 0), 2, 1)[1:]
        == ((1.0, 0.0, 0.0), False),
    )
    check(
        "finite",
        "ik",
        "拒绝非法坐标",
        lambda: m.ik((0, 0, 0), (1, 0, 0), (0, float("nan"), 0), 1, 1),
        "rejected",
    )
    path = "assets/landscape.py"
    m = module(path)

    def forest():
        pts = m.scatter(37, 35, (-4, -4, 4, 4), 0.6, [(0, 0, 1)])
        return (
            pts == m.scatter(37, 35, (-4, -4, 4, 4), 0.6, [(0, 0, 1)])
            and len(pts) == 35
            and all(dist(p, (0, 0)) >= 1 for p in pts)
            and all(dist(p, q) >= 0.6 for i, p in enumerate(pts) for q in pts[:i])
        )

    check("forest", "scatter", "有间距、空地和确定种子", forest)
    check(
        "capacity",
        "scatter",
        "空间不足明确失败",
        lambda: m.scatter(1, 4, (0, 0, 0.1, 0.1), 1),
        "rejected",
    )
    check(
        "roots",
        "wind",
        "根固定梢端随时间变化",
        lambda: m.wind(2, 3, 0, 1) == 0 and m.wind(2, 3, 1, 1) != m.wind(2, 3, 1, 2),
    )
    check(
        "birth",
        "particle",
        "粒子只在存活期出现",
        lambda: m.particle(3, 4, 1, (0, 0, 0), (0, 0, 1)) is None
        and m.particle(5, 4, 1, (0, 0, 0), (0, 0, 1)) is None,
    )
    check(
        "replay",
        "particle",
        "重力和倒拨可复现",
        lambda: m.particle(0.5, 0, 1, (0, 0, 0), (0, 0, 2), gravity=4)
        == (0.0, 0.0, 0.5),
    )
    check(
        "slope",
        "scatter",
        "禁用过陡地形",
        lambda: m.scatter(
            37, 3, (-1, -1, 1, 1), 0.1, height=lambda x, y: 2 * x, max_slope=0.7
        ),
        "rejected",
    )
    path = "assets/production.py"
    m = module(path)

    def cue(shots, events, frames=100):
        return m.timeline(shots, events, frames, "30000/1001", 44100)

    check(
        "sample",
        "timeline",
        "分数帧率采样点按绝对时钟",
        lambda: cue([("a", 0, 40), ("b", 40, 100)], [("tap", 40)])["tap"]
        == ("b", 0, 58859),
    )
    for key, shots, events in [
        ("gap", [("a", 0, 42), ("b", 43, 100)], []),
        ("overlap", [("a", 0, 45), ("b", 44, 100)], []),
        ("repeat", [("a", 0, 100)], [("a", 20), ("a", 21)]),
        ("off", [("a", 0, 100)], [("x", 100)]),
    ]:
        check(
            key,
            "timeline",
            "拒绝非法镜头或事件 " + key,
            lambda: cue(shots, events),
            "rejected",
        )
    check(
        "crop",
        "crop",
        "可行的固定主体裁切",
        lambda: m.crop((1600, 900), (1, 1), [(800, 150, 1200, 420)], 20)
        == (350, 0, 1250, 900),
    )
    check(
        "unsafe",
        "crop",
        "跨画幅丢失主体时拒绝强裁",
        lambda: m.crop((1600, 900), (9, 16), [(0, 10, 1500, 860)], 0) is None,
    )
    check(
        "duck",
        "duck",
        "叠加避让窗不重复压低",
        lambda: m.duck(1.1, [(1, 1.2), (1.05, 2)], 0.1, 0.2, 0.4) == 0.4,
    )
    check(
        "restore",
        "duck",
        "窗外回到原增益",
        lambda: m.duck(2.3, [(1, 2)], 0.1, 0.2, 0.4) == 1,
    )
    check(
        "clip",
        "mix",
        "混音超峰值拒绝",
        lambda: m.mix([[0.6, 0.9], [0.6, 0.1]]),
        "rejected",
    )
    check("tail", "mix", "拒绝不等长声轨", lambda: m.mix([[0.3, 0.3], [0]]), "rejected")
    check(
        "ratio",
        "crop",
        "画幅输入约分",
        lambda: m.crop((960, 540), (1080, 1920), [(400, 60, 510, 450)])
        == (331, 6, 628, 534),
    )
    check(
        "thirty",
        "timeline",
        "换时基定位事件",
        lambda: m.timeline([("a", 0, 90)], [("hit", 39)], 90, 30, 44100)["hit"]
        == ("a", 39, 57330),
    )
    check(
        "sum",
        "mix",
        "保留样本和静音尾部",
        lambda: m.mix([[0.5, -0.3, 0], [0.25, 0.3, 0]]) == [0.75, 0.0, 0.0],
    )
    path = "assets/inventory.py"
    m = module(path)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "media.wav").write_bytes(b"x")

        def changed():
            inv = m.inventory(folder, [("media.wav", "self", "local")])
            (folder / "media.wav").write_bytes(b"y")
            return m.verify(folder, inv) == ["media.wav"]

        check("drift", "verify", "返修发现同名素材已变化", changed)
        check(
            "rights",
            "inventory",
            "来源不明不能冒充完成核对",
            lambda: m.inventory(folder, [("media.wav", "", "")]),
            "rejected",
        )
        check(
            "missing",
            "inventory",
            "丢失的绑定依赖不能静默通过",
            lambda: m.inventory(folder, [("missing", "test", "local")]),
            "rejected",
        )
        check(
            "glb",
            "glb",
            "非模型文件拒绝解析",
            lambda: m.glb(folder / "media.wav"),
            "rejected",
        )

        def model(index):
            doc = dict(
                asset={"version": "2.0"},
                nodes=[{"name": "Root", "children": [index]}, {"name": "Hand"}],
                skins=[{"joints": [0, 1]}],
                images=[{"uri": "base.png"}],
                animations=[{"name": "blink"}],
                meshes=[
                    {
                        "primitives": [{"targets": [{}]}],
                        "extras": {"targetNames": ["Lid"]},
                    }
                ],
            )
            raw = json.dumps(doc).encode()
            raw += b" " * (-len(raw) % 4)
            f = folder / "test.glb"
            f.write_bytes(
                struct.pack("<4sIII4s", b"glTF", 2, 20 + len(raw), len(raw), b"JSON")
                + raw
            )
            info = m.glb(f)
            return (
                info["nodes"][0]["children"] == ["Hand"]
                and info["skins"] == [["Root", "Hand"]]
                and info["morphs"] == [dict(names=["Lid"], count=1)]
                and info["external"] == ["base.png"]
                and info["animations"] == ["blink"]
            )

        check("metadata", "glb", "解析骨架、形态键与外链声明", lambda: model(1))
        check("child", "glb", "拒绝越界子节点", lambda: model(2), "rejected")
