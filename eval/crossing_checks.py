"""Paired screen-space checks. A missing production API must fail each probe."""

import importlib.util
import inspect


def crossing_checks(root, eq):
    path = "assets/crossing.py"
    m = None
    if (root / path).is_file():
        spec = importlib.util.spec_from_file_location("crossing", root / path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)

    def test(key, name, goal, fn, want=True):
        f = getattr(m, name, None)
        try:
            got = fn(f) if f else "missing"
        except ValueError:
            got = "rejected"
        eq(
            "crossing." + key,
            path,
            str(inspect.getsourcelines(f)[1] if f else 1),
            goal,
            got,
            want,
        )

    def walk(f, t, start=10, end=90):
        return f(t, 2, 42, start, end, 4, 10, 6)

    test(
        "plant",
        "walk",
        "每帧至少单脚支撑",
        lambda f: all(any(walk(f, i)[2]) for i in range(45)),
    )
    test(
        "end",
        "walk",
        "两端双脚收稳",
        lambda f: walk(f, 0)[0] == 10
        and walk(f, 60)[0] == 90
        and walk(f, 60)[2] == (True, True),
    )
    test(
        "reverse",
        "walk",
        "镜像行进与抬脚",
        lambda f: all(
            abs(walk(f, t)[0] + walk(f, t, 90, 10)[0] - 100) < 1e-8 for t in range(43)
        )
        and min(p[1] for p in walk(f, 7)[1]) == -10,
    )
    test(
        "hold",
        "walk",
        "静止不产生踏步",
        lambda f: walk(f, 7, 20, 20)[2] == (True, True),
    )
    test(
        "seek",
        "walk",
        "乱序求值",
        lambda f: [walk(f, t) for t in (31, 5, 13)]
        == [walk(f, t) for t in (13, 5, 31)][::-1],
    )
    test("span", "walk", "拒绝零时长", lambda f: f(0, 1, 1, 0, 20, 2, 5, 3), "rejected")
    test(
        "frequency",
        "walk",
        "拒绝无步数",
        lambda f: f(0, 1, 2, 0, 20, 0, 5, 3),
        "rejected",
    )
    test("nan", "walk", "拒绝无效坐标", lambda f: walk(f, 2, float("nan")), "rejected")
    p = [(3, 7), (4, 8), (5, 9)]
    q = [(0, 0), (1, 1), (2, 2)]
    test("ride", "slips", "移动台面相对锁定", lambda f: f(p, [True] * 3, q, 0.5) == [])
    test(
        "slow",
        "slips",
        "缓慢累积足滑",
        lambda f: f(
            [(x + i * 0.3, y) for i, (x, y) in enumerate(p)], [True] * 3, q, 0.5
        )
        == [2],
    )
    test(
        "reset",
        "slips",
        "新落点重设基准",
        lambda f: f(p, [True, False, True], [(0, 0)] * 3, 0) == [],
    )
    test(
        "align",
        "slips",
        "台面时基不一致",
        lambda f: f(p, [True] * 3, q[:2], 0),
        "rejected",
    )
    test(
        "zero",
        "slips",
        "全程悬空不能证明锁足",
        lambda f: f(p, [False] * 3, q, 1),
        "rejected",
    )
    test(
        "silhouette",
        "visible",
        "只计主体像素和遮挡并集",
        lambda f: f(bytes([1, 1, 0, 1]), [bytes([1, 0, 1, 0]), bytes([1, 1, 0, 0])])
        == 1 / 3,
    )
    test(
        "empty",
        "visible",
        "空主体不能算作完整可见",
        lambda f: f(bytes(4), []),
        "rejected",
    )
    test(
        "size",
        "visible",
        "蒙版尺寸冲突",
        lambda f: f(bytes([1]), [bytes(2)]),
        "rejected",
    )
    test(
        "return",
        "hidden",
        "遮挡窗及重现帧",
        lambda f: f([1, 0.1, 0.2, 0.8, 0], 0.5) == [(1, 3), (4, None)],
    )
    test("edge", "hidden", "等于阈值仍可见", lambda f: f([0.5, 0.5], 0.5) == [])
    test("range", "hidden", "拒绝异常可见率", lambda f: f([1, 1.1], 0.5), "rejected")
