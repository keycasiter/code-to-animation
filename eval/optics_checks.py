"""Behavioural comparisons against either independent production tree."""

import importlib.util
import inspect
from tempfile import TemporaryDirectory
from pathlib import Path


def optics_checks(root, eq):
    path = ""

    def module(p):
        nonlocal path
        path = p
        if not (root / p).exists():
            return None
        spec = importlib.util.spec_from_file_location(Path(p).stem, root / p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test(name, api, goal, call, expected=True):
        f = getattr(m, api, None)
        try:
            v = call() if f else "missing"
        except ValueError:
            v = "rejected"
        eq(
            "optics." + name,
            path,
            str(inspect.getsourcelines(f)[1] if f else 1),
            goal,
            v,
            expected,
        )

    def reject(name, api, goal, call):
        test(name, api, goal, call, "rejected")

    m = module("assets/optics.py")
    ring = [(9, 0), (12, 0), (12, 2), (9, 2)]
    test(
        "profile",
        "profile",
        "变更截面方向后体积一致",
        lambda: abs(m.profile(ring[::-1])["volume"] - 126 * 3.141592653589793) < 1e-6,
    )
    for key, bad in [
        ("cross", [ring[i] for i in [0, 2, 1, 3]]),
        ("axis", [(0, 0), *ring]),
        ("duplicate", ring + ring[:1]),
        ("nan", [(float("nan"), 0), *ring]),
        ("flat", [(1, 1), (2, 2), (3, 3)]),
    ]:
        reject(key, "profile", "无效机械截面 " + key, lambda: m.profile(bad))
    test("sag", "sag", "球面边缘弧高", lambda: abs(m.sag(5, 3) - 1) < 1e-9)
    reject("aperture", "sag", "口径越界", lambda: m.sag(4, 5))
    test(
        "solid",
        "lens_mesh",
        "正负曲面共用边界",
        lambda: len(m.lens_mesh(8, 4, 30, -30, 8, 32)[0]) == 514,
    )
    reject("pierce", "lens_mesh", "镜面交叉", lambda: m.lens_mesh(8, 1, 10, -10, 8, 32))
    test(
        "weave",
        "weave",
        "纹理双向周期",
        lambda: abs(m.weave(0.13, 0.69) - m.weave(2.13, -1.31)) < 1e-7,
    )
    test(
        "relief",
        "weave",
        "交错编织高度有变化",
        lambda: abs(m.weave(0, 0) - m.weave(0.5, 0.5)) > 0.1,
    )
    test(
        "quality",
        "segments",
        "圆周公差随半径变化",
        lambda: m.segments(33, 0.01) > m.segments(12, 0.01) >= 32,
    )
    reject("tolerance", "segments", "负公差", lambda: m.segments(15, -0.02))

    def fit(**changes):
        data = dict(
            aperture=21.7,
            thickness=6.8,
            lower=100,
            upper=-95,
            bore=20,
            seat=21.95,
            step=2.2,
            pole=0.35,
            rim=7.6,
        )
        return m.seat_clearance(**{**data, **changes})

    test(
        "clearance",
        "seat_clearance",
        "沉台净空",
        lambda: abs(fit()["radial"] - 0.25) < 1e-9,
    )
    reject("wide", "seat_clearance", "超出沉台", lambda: fit(aperture=22.1))
    reject("low", "seat_clearance", "下镜面撞台阶", lambda: fit(pole=0.05))
    reject("high", "seat_clearance", "镜面露出保护边", lambda: fit(rim=7))
    test(
        "bound",
        "cap_bound",
        "球冠误差单调",
        lambda: 0 < m.cap_bound(2, 55) < m.cap_bound(3, 55),
    )
    reject("diameter", "cap_bound", "非法三角边界", lambda: m.cap_bound(11, 5))
    m = module("scripts/step_ring.py")
    test(
        "measure",
        "compare",
        "回读机械尺寸",
        lambda: m.compare([30, 30, 5], [30.002, 30, 5], 0.01) < 0.01,
    )
    reject(
        "units",
        "compare",
        "单位错位",
        lambda: m.compare([30, 30, 5], [0.03, 0.03, 0.005], 0.01),
    )
    reject("bounds", "compare", "漏轴", lambda: m.compare([30, 30, 5], [30, 30], 0.01))
    m = module("assets/mastering.py")
    test("white", "pq", "100 nit 标准码值", lambda: abs(m.pq(100) - 0.5080784) < 1e-6)
    test("peak", "pq", "10000 nit 峰值", lambda: m.pq(10000) == 1)
    reject("over", "pq", "超标亮度", lambda: m.pq(10001))
    reject("dark", "pq", "负亮度", lambda: m.pq(-1))
    test("front", "pan", "正中定位", lambda: tuple(m.pan(0)) == (0, 0, 1, 0, 0, 0))
    test("rear", "pan", "左后定位", lambda: max(m.pan(-110)) == m.pan(-110)[4] == 1)
    test(
        "power",
        "pan",
        "全周等功率",
        lambda: all(
            abs(sum(v * v for v in m.pan(i)) - 1) < 1e-8 and m.pan(i)[3] == 0
            for i in range(-180, 181)
        ),
    )
    test("wrap", "pan", "后方跨界连续", lambda: tuple(m.pan(180)) == tuple(m.pan(-180)))
    test(
        "fold",
        "fold",
        "中央降混",
        lambda: all(abs(v - 0.70710678) < 1e-6 for v in m.fold(m.pan(0))),
    )
    reject("count", "fold", "缺失声道", lambda: m.fold((1, 2, 3)))
    reject("phase", "fold", "无效采样", lambda: m.fold((0, 0, float("nan"), 0, 0, 0)))
    m = module("assets/revisions.py")
    graph = {"wide": ["lamp", "lens"], "detail": ["lens"], "end": ["wide"]}
    test(
        "affected",
        "affected",
        "传递依赖",
        lambda: m.affected(graph, ["lamp"]) == ["end", "wide"],
    )
    test(
        "none", "affected", "不影响独立镜头", lambda: m.affected(graph, ["door"]) == []
    )
    reject(
        "cycle",
        "affected",
        "循环依赖",
        lambda: m.affected({"a": ["b"], "b": ["a"]}, ["a"]),
    )
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "edits.db"
        sources = {"lamp": b"a", "lens": b"b"}
        test(
            "write",
            "publish",
            "首次交付",
            lambda: m.publish(db, 0, "A", sources, graph) == 1,
        )
        reject(
            "missing",
            "publish",
            "引用缺失",
            lambda: m.publish(db, 1, "B", {"lamp": b"x"}, graph),
        )
        test(
            "next",
            "publish",
            "新修订",
            lambda: m.publish(db, 1, "B", dict(sources, lamp=b"X"), graph) == 2,
        )
        reject(
            "stale",
            "publish",
            "拒绝陈旧写入",
            lambda: m.publish(db, 1, "C", sources, graph),
        )
        test(
            "restore",
            "restore",
            "回退不改旧版本",
            lambda: m.restore(db, 2, "D", 1) == 3
            and m.read(db, 3)[0] == sources
            and m.read(db, 2)[0]["lamp"] == b"X",
        )
        reject("unknown", "read", "修订不存在", lambda: m.read(db, 7))
