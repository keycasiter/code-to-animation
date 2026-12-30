"""Independent inputs for old and new production roots."""

import importlib.util
import inspect
import tempfile
from pathlib import Path
import sys
import types
from PIL import Image


def workflow_checks(root, eq):
    def load(p):
        if not (root / p).is_file():
            return None
        package = "_workflow_" + str(id(root))
        mod = types.ModuleType(package)
        mod.__path__ = [str((root / p).parent)]
        sys.modules[package] = mod
        spec = importlib.util.spec_from_file_location(
            package + "." + Path(p).stem, root / p
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        saved = sys.path[:]
        previous = {
            k: v
            for k, v in sys.modules.items()
            if k == "assets" or k.startswith("assets.")
        }
        try:
            for name in previous:
                del sys.modules[name]
            spec.loader.exec_module(mod)
        finally:
            sys.path[:] = saved
            for name in list(sys.modules):
                if name == "assets" or name.startswith("assets."):
                    del sys.modules[name]
            sys.modules.update(previous)
        return mod

    def test(k, api, what, fn, expected=True):
        line = 1
        if (
            m is None
            or not hasattr(m, api)
            or (
                k in {"fit", "edge", "lost", "behind"}
                and not hasattr(m.Reel, "preflight")
            )
        ):
            result = "missing"
        else:
            try:
                line = inspect.getsourcelines(getattr(m, api))[1]
                result = fn()
            except ValueError:
                result = "rejected"
        eq("workflow." + k, p, str(line), what, result, expected)

    p = "assets/blocking.py"
    m = load(p)
    a = (0.0, 0.0, 0.0)
    b = (1.0, 0.0, 0.0)
    test(
        "step",
        "stride",
        "步内抬脚",
        lambda: m.stride(a, b, 0.5, 0.2) == (0.5, 0.0, 0.2),
    )
    test("plant", "stride", "越过落脚时刻锁定", lambda: m.stride(a, b, 1.2, 0.2) == b)
    test("height", "stride", "拒绝负抬升", lambda: m.stride(a, b, 0.5, -1), "rejected")
    test(
        "pose",
        "pose",
        "无序取样与夹持",
        lambda: [m.pose([(1, a), (3, b)], t)[0] for t in [4, 2, 0, 2]]
        == [1, 0.5, 0, 0.5],
    )
    test(
        "duplicate",
        "pose",
        "重复关键姿态",
        lambda: m.pose([(1, a), (1, b)], 1),
        "rejected",
    )
    test(
        "bind",
        "handoff",
        "先握住再松手且只触发一次",
        lambda: [m.handoff(i, 1, 3) for i in range(5)]
        == [
            (True, False, False),
            (True, True, True),
            (True, True, False),
            (False, True, False),
            (False, True, False),
        ],
    )
    test("gap", "handoff", "无接触区拒绝过手", lambda: m.handoff(0, 3, 2), "rejected")
    test(
        "grip",
        "audit",
        "偏离抓点和道具跳变可定位",
        lambda: m.audit([a, a, b], [a, b, b], [a, a, b], 1, 2, 0.01, 0.5)
        == {"giver": [1], "receiver": [], "jump": [2]},
    )
    test(
        "len",
        "audit",
        "缺手部样本",
        lambda: m.audit([a, a, b], [a, b], [a, a, b], 1, 2, 0.01, 0.5),
        "rejected",
    )
    test(
        "follow",
        "follow",
        "次级摆动具有迟滞",
        lambda: 0 < m.follow([0, 1, 1], 24, 3, 0.8)[1] < 1,
    )
    test(
        "settle",
        "follow",
        "不同帧率同秒采样",
        lambda: abs(
            m.follow([0] + [1] * 24, 24, 2, 0.8)[-1]
            - m.follow([0] + [1] * 48, 48, 2, 0.8)[-1]
        )
        < 0.001,
    )
    p = "assets/reel.py"
    m = load(p)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "a").write_text("1")
        (d / "b").write_text("2")
        doc = {
            "fps": 24,
            "size": [12, 8],
            "revision": "v1",
            "shots": [
                {"id": "x", "frames": 2, "inputs": ["a"]},
                {"id": "y", "frames": 2, "inputs": ["b"]},
            ],
            "events": {"go": 2},
        }

        def build(config=doc):
            return m.Reel(d, config, d / "cache")

        def draw(i, row, dest):
            Image.new("RGB", (12, 8), (i, 2, 3)).save(dest)

        def run():
            r = build()
            r.render(draw, limit=2)
            return build().pending() == [2, 3]

        test(
            "inputType",
            "Reel",
            "拒绝单字符串依赖",
            lambda: build(dict(doc, inputs="a")),
            "rejected",
        )
        test(
            "eventType",
            "Reel",
            "拒绝错误事件表",
            lambda: build(dict(doc, events=[])),
            "rejected",
        )

        def marks(i, shot):
            return {"palm": dict(x=0.96 if i == 2 else 0.5, y=0.5, inside=True)}

        def check(fn=marks, pad=(0, 0)):
            return build().preflight(fn, {"palm": pad}, margin=0.02)

        test("fit", "Reel", "构图中心均入画", lambda: check()["frames"] == 4)
        test(
            "edge",
            "Reel",
            "按投影半宽拦截边缘裁切",
            lambda: check(pad=(0.03, 0.01)),
            "rejected",
        )
        test(
            "lost", "Reel", "丢失手部标记", lambda: check(lambda i, row: {}), "rejected"
        )
        test(
            "behind",
            "Reel",
            "近裁面外中心",
            lambda: check(lambda i, row: {"palm": dict(inside=False, x=0.5, y=0.5)}),
            "rejected",
        )
        test("resume", "Reel", "中断后只补缺帧", run)

        def reuse():
            r = build()
            r.render(draw)
            return r.pending() == [] and r.events["go"] == ("y", 0, 4000)

        test("reuse", "Reel", "跨进程复用与事件时钟", reuse)

        def damage():
            r = build()
            r.paths()[1].write_bytes(b"broken")
            return build().pending() == [1]

        test("damage", "Reel", "损坏只影响一帧", damage)

        def partial():
            r = build()
            r.render(draw)
            (d / "b").write_text("3")
            return build().pending() == [2, 3]

        test("partial", "Reel", "改道具只影响引用镜头", partial)
        test(
            "revision",
            "Reel",
            "渲染设置变化失效",
            lambda: len(build(dict(doc, revision="v2")).pending()) == 4,
        )
        test(
            "event",
            "Reel",
            "共享事件变化不可复用旧帧",
            lambda: len(build(dict(doc, events={"go": 1})).pending()) == 4,
        )
        test("missing", "Reel", "未完成不得交付", lambda: build().paths(), "rejected")
        test(
            "escape",
            "Reel",
            "拒绝外部素材",
            lambda: build(
                dict(doc, shots=[dict(id="s", frames=3, inputs=[str(d / "b")])])
            ),
            "rejected",
        )
        test(
            "invalid",
            "Reel",
            "拒绝缺帧文件",
            lambda: build().render(lambda i, row, f: f.write_bytes(b"bad")),
            "rejected",
        )
        test(
            "range",
            "Reel",
            "拒绝尾后事件",
            lambda: build(dict(doc, events={"go": 4})),
            "rejected",
        )
    p = "assets/finishing.py"
    m = load(p)
    test(
        "color",
        "linear",
        "sRGB 18%附近",
        lambda: abs(m.linear("#808080")[0] - 0.21586) < 0.0001,
    )
    test("hex", "linear", "非法色值", lambda: m.linear("#322"), "rejected")
    test(
        "estimate",
        "budget",
        "帧预算和磁盘余量",
        lambda: m.budget([1, 3], 100, 200, 50000, 1.25)
        == {"seconds": 250, "bytes": 25000, "fits": True},
    )
    test(
        "space",
        "budget",
        "预算不足",
        lambda: not m.budget([2], 100, 200, 15000, 1.25)["fits"],
    )
    p = "scripts/inspect_cut.py"
    m = load(p)
    test(
        "black",
        "scan",
        "单帧黑场",
        lambda: m.scan([bytes([v]) for v in (45, 0, 45)])["black"] == [1],
    )
    test(
        "flash",
        "scan",
        "单帧闪白",
        lambda: m.scan([bytes([v]) for v in (45, 255, 45)])["white"] == [1],
    )
    test(
        "freeze",
        "scan",
        "静止区间按帧定位",
        lambda: m.scan([b"J"] * 6 + [b"K"], hold=6)["still"] == [[0, 6]],
    )
    test(
        "intent",
        "scan",
        "有意停顿按区间豁免",
        lambda: not m.scan([b"J"] * 6 + [b"K"], hold=6, allowed=[(0, 6)])["still"],
    )
    test("empty", "scan", "空输入不可报告正常", lambda: m.scan([]), "rejected")
    p = "scripts/audience.py"
    m = load(p)
    data = {"task": "who", "frames": 50, "responses": []}
    test(
        "blank",
        "summarize",
        "未观察不出评分",
        lambda: m.summarize(data)["status"] == "NOT_RUN",
    )
    resp = {"viewer": "01", "frame": 12, "answer": "blue", "device": "phone"}
    test(
        "viewer",
        "summarize",
        "记录真实观察时点",
        lambda: m.summarize(dict(data, responses=[resp]))["frames"] == [12],
    )
    test(
        "same",
        "summarize",
        "拒绝重复票",
        lambda: m.summarize(dict(data, responses=[resp, resp])),
        "rejected",
    )
    test(
        "beyond",
        "summarize",
        "拒绝越界时间",
        lambda: m.summarize(dict(data, responses=[dict(resp, frame=50)])),
        "rejected",
    )

    p = "scripts/sequence.py"
    m = load(p)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        Image.new("RGB", (12, 8), "red").save(d / "a.png")
        Image.new("RGB", (12, 8), "blue").save(d / "b.png")

        Image.new("P", (12, 8), 0).save(d / "transparent.png", transparency=0)

        def animate(cues):
            config = dict(
                fps=24, size=[12, 8], revision="1", shots=[dict(id="a", frames=12)]
            )
            plan = m.reel.Reel(d, config, d / "work")
            m.encode(plan, d / "out.mp4", cues)
            return (d / "out.mp4").stat().st_size > 0

        test(
            "first",
            "encode",
            "预演缺失首帧",
            lambda: animate([[1, "a.png"]]),
            "rejected",
        )
        test(
            "twice",
            "encode",
            "预演同帧重复定义",
            lambda: animate([[0, "a.png"], [0, "b.png"]]),
            "rejected",
        )
        test(
            "alpha",
            "encode",
            "拒绝带透明色的索引图",
            lambda: animate([[0, "transparent.png"]]),
            "rejected",
        )
        test(
            "proxy",
            "encode",
            "用独立姿态图编码预演",
            lambda: animate([[0, "a.png"], [6, "b.png"]]),
        )

    p = "assets/dynamics.py"
    m = load(p)
    test(
        "gapNoise",
        "crossings",
        "抑制接触颤动的重复起音",
        lambda: m.crossings([1, 0.01, 0.02, 0.0, 0.5, 0.01], 0.01, 0.1) == [1, 5],
    )
    test(
        "resting",
        "crossings",
        "初始接触不产生碰撞",
        lambda: m.crossings([0, 0.02, 0], 0.01, 0.1) == [],
    )
    test(
        "limits",
        "crossings",
        "非法接触范围拒绝",
        lambda: m.crossings([0], 0.2, 0.1),
        "rejected",
    )
    test(
        "scale",
        "rest_map",
        "换体型重映射根位移",
        lambda: m.rest_map([(1, 2, 3), (2, 2, 3)], (1, 2, 3), (0, 0, 1), 0.5)
        == [(0, 0, 1), (0.5, 0, 1)],
    )
    test(
        "mass",
        "rigid",
        "非法质量在写入场景前拒绝",
        lambda: m.rigid(None, mass=0),
        "rejected",
    )
