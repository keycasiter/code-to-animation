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

    def run(f, t, a=100, b=420):
        return f(t, 0, 48, a, b, 8, 22, 16)

    def probe(key, goal, fn):
        test("sprint_" + key, "sprint", goal, fn)

    probe(
        "flight",
        "跑动中有腾空采样",
        lambda f: all(not any(run(f, i)[2]) for i in [5, 11, 17, 23, 29, 35, 41]),
    )
    probe(
        "feet",
        "支撑标记对应足底零高度",
        lambda f: all(
            flag == (p[1] == 0) and p[1] <= 0
            for i in range(49)
            for p, flag in zip(*run(f, i)[1:])
        ),
    )
    probe(
        "plant",
        "逐脚固定支撑",
        lambda f: all(
            not m.slips(
                [run(f, i)[1][j] for i in range(49)],
                [run(f, i)[2][j] for i in range(49)],
                [(0, 0)] * 49,
                0.0001,
            )
            for j in (0, 1)
        ),
    )
    probe(
        "mirror",
        "反向向左髋部镜像",
        lambda f: all(
            abs(run(f, i)[0][0] + run(f, i, 420, 100)[0][0] - 520) < 1e-7
            for i in range(49)
        ),
    )
    probe("turn", "偶数步折返保留脚身份", lambda f: run(f, 48) == run(f, 0, 420, 100))
    probe(
        "rest",
        "前后固定双脚",
        lambda f: run(f, -2) == run(f, 0)
        and run(f, 50) == run(f, 48)
        and all(run(f, 48)[2]),
    )
    probe(
        "brake",
        "最后落脚压低并回稳",
        lambda f: run(f, 44)[0][1] > 6 and run(f, 48)[0][1] == 0,
    )
    probe(
        "slow",
        "起步和制动速度低于中段",
        lambda f: 0
        < run(f, 48)[0][0] - run(f, 47)[0][0]
        < run(f, 24)[0][0] - run(f, 23)[0][0],
    )
    probe(
        "seek",
        "小数帧乱序重采样",
        lambda f: [run(f, t) for t in [12.4, 23, 33]]
        == [run(f, t) for t in [33, 23, 12.4]][::-1],
    )
    for label, desc, index, value in [
        ("odd", "拒绝无法直接折返的奇数步", 5, 7),
        ("few", "拒绝退化时序", 5, 2),
        ("lift", "拒绝无离地高度", 6, 0),
        ("still", "拒绝原地误跑", 4, 100),
        ("gap", "拒绝负步距", 7, -1),
        ("nan", "拒绝坏坐标", 3, float("nan")),
        ("zero", "拒绝零时长", 2, 0),
    ]:
        args = [10, 0, 48, 100, 420, 8, 20, 14]
        args[index] = value
        test("sprint_" + label, "sprint", desc, lambda f: f(*args), "rejected")
