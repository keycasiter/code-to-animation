"""Paired tests on trusted production trees."""

import importlib.util
import inspect


def ensemble_checks(root, eq):
    path = "assets/ensemble.py"
    m = None
    if (root / path).exists():
        spec = importlib.util.spec_from_file_location("ensemble", root / path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)

    def test(name, fn, goal, call, expected=True):
        f = getattr(m, fn, None)
        try:
            result = call() if f else "missing"
        except ValueError:
            result = "rejected"
        eq(
            "ensemble." + name,
            path,
            str(inspect.getsourcelines(f)[1] if f else 1),
            goal,
            result,
            expected,
        )

    def reject(name, fn, goal, call):
        test(name, fn, goal, call, "rejected")

    p = [(0, 0), (10, 0), (20, 0)]
    q = [(6, 0), (6, 0), (6, 0)]
    test(
        "sweep",
        "contact",
        "两帧间高速穿越",
        lambda: abs(m.contact(p, q, 2) - 0.4) < 1e-8,
    )
    test(
        "reverse",
        "contact",
        "双方相向运动",
        lambda: abs(m.contact(p, p[::-1], 2) - 0.9) < 1e-8,
    )
    test("tangent", "contact", "擦边接触", lambda: m.contact(p, [(6, 2)] * 3, 2) == 0.6)
    test(
        "miss", "contact", "未接触不触发", lambda: m.contact(p, [(6, 3)] * 3, 2) is None
    )
    test("initial", "contact", "首帧相交", lambda: m.contact(p, p, 1) == 0)
    reject("length", "contact", "不同步轨迹", lambda: m.contact(p, q[:1], 1))
    reject(
        "nan", "contact", "无效坐标", lambda: m.contact(p, [(1, float("nan"))] * 3, 1)
    )
    reject("radius", "contact", "错误半径", lambda: m.contact(p, q, -1))
    test(
        "bounce",
        "reflect",
        "斜面反弹",
        lambda: all(
            abs(x - y) < 1e-8 for x, y in zip(m.reflect((8, 0), (-1, -1)), (0, -8))
        ),
    )
    test(
        "relative",
        "reflect",
        "移动表面的相对速度",
        lambda: m.reflect((8, 1), (-1, 0), (1, 0), 0.5) == (-2.5, 1),
    )
    reject("out", "reflect", "背离不撞", lambda: m.reflect((1, 0), (1, 0)))
    reject("normal", "reflect", "零法线", lambda: m.reflect((1, 0), (0, 0)))
    reject("gain", "reflect", "非法弹性", lambda: m.reflect((1, 0), (-1, 0), bounce=2))
    test(
        "pulse",
        "accent",
        "视线先于身体",
        lambda: m.accent(11, 10, 0, 1, 2, 3) == 1 and m.accent(11, 10, 2, 1, 2, 3) == 0,
    )
    test("rest", "accent", "释放后回到静止", lambda: m.accent(20, 10, 1, 3, 1, 5) == 0)
    reject("early", "accent", "拒绝负延迟", lambda: m.accent(5, 10, -2, 1, 1, 2))
    test(
        "cover",
        "occlusion",
        "重叠遮挡不重复计数",
        lambda: m.occlusion((0, 0, 10, 10), [(0, 0, 6, 10), (2, 0, 8, 10)]) == 0.8,
    )
    test(
        "clip",
        "occlusion",
        "画外不计",
        lambda: m.occlusion((0, 0, 10, 10), [(-4, 4, 3, 20)]) == 0.18,
    )
    reject("box", "occlusion", "退化保护区", lambda: m.occlusion((1, 1, 1, 1), []))
    test(
        "flip",
        "crossings",
        "中间相遇后交换",
        lambda: m.crossings([2, 3, 4, 5], [5, 3, 3, 2]) == [2],
    )
    test(
        "pass", "crossings", "同侧往返", lambda: m.crossings([1, 2, 1], [3, 2, 3]) == []
    )
    reject("align", "crossings", "检查全片长度", lambda: m.crossings([1], [2, 3]))

    def settle(f):
        return m.settle(f, 10, 15, 23, 36, (12, 8))

    test("load_rest", "settle", "释放前无响应", lambda: settle(9) == (0, 0))
    test("load_down", "settle", "最大承重退让", lambda: settle(15) == (6, 8))
    test("load_recover", "settle", "回稳后的水平接手", lambda: settle(23) == (12, 0))
    test("load_end", "settle", "最终与原轨迹无缝汇合", lambda: settle(37) == (0, 0))
    test(
        "load_mirror",
        "settle",
        "反向交付",
        lambda: m.settle(15, 10, 15, 23, 36, (-12, 8)) == (-6, 8),
    )
    reject(
        "load_order",
        "settle",
        "时间段必须有序",
        lambda: m.settle(3, 1, 4, 4, 9, (12, 8)),
    )
    reject(
        "load_float",
        "settle",
        "拒绝无穷坐标",
        lambda: m.settle(3, 1, 4, 5, 9, (float("inf"), 8)),
    )
    reject(
        "load_negative",
        "settle",
        "屏幕下沉方向不能为负",
        lambda: m.settle(3, 1, 4, 5, 9, (1, -2)),
    )

    times = (8, 20, 25, 49, 54, 72)

    def jump(f, a=(30, 400), b=(270, 400), t=times, off=(0, 0), bend=28):
        return m.leap(f, t, a, b, 72, 128, bend, off)

    def accel(j):
        v = [jump(f)[0][j] for f in range(25, 50)]
        return [c - 2 * b + a for a, b, c in zip(v, v[1:], v[2:])]

    def leap(name, goal, fn):
        test("leap_" + name, "leap", goal, fn)

    leap("speed", "腾空水平等速", lambda: max(map(abs, accel(0))) < 1e-7)
    leap(
        "gravity",
        "髋落差符合抛物线",
        lambda: max(abs(d - 8 * 128 / 24**2) for d in accel(1)) < 1e-7,
    )
    leap(
        "plant",
        "预备时脚掌不移",
        lambda: all(jump(f)[1:] == ((30, 400), True) for f in range(0, 26)),
    )
    leap(
        "flight",
        "空中收腿且无假支撑",
        lambda: all(not jump(f)[2] and jump(f)[1][1] < 400 for f in range(26, 49))
        and jump(37)[1][1] - jump(37)[0][1] < 72,
    )
    leap(
        "low",
        "落地后缓冲和站稳",
        lambda: jump(54)[0][1] == 356 and jump(77)[0] == (270, 328),
    )
    leap(
        "floor",
        "落地锁定平移台面",
        lambda: jump(53, off=(-5, 7))[1:] == ((265, 407), True)
        and jump(20, off=(-5, 7)) == jump(20),
    )
    leap(
        "reverse",
        "反向落在异高目标",
        lambda: jump(49, b=(-200, 440))[1:] == ((-200, 440), True)
        and jump(37, b=(-200, 440))[0][0] < 30,
    )
    leap(
        "seek",
        "任意次序重算姿态一致",
        lambda: list(reversed([jump(f) for f in reversed(times)]))
        == [jump(f) for f in times],
    )
    leap(
        "vertical",
        "原地纵跳水平不漂",
        lambda: all(jump(f, b=(30, 400))[0][0] == 30 for f in range(73)),
    )
    for key, goal, fn in [
        ("timing", "拒绝空中零时长", lambda: jump(10, t=(8, 20, 25, 25, 54, 72))),
        ("reach", "拒绝超过站高的下蹲", lambda: jump(30, bend=76)),
        ("nan", "拒绝非有限平台位移", lambda: jump(30, off=(float("nan"), 2))),
        ("ledge", "拒绝无上升段的落差", lambda: jump(32, b=(30, 1000))),
    ]:
        reject("leap_" + key, "leap", goal, fn)
