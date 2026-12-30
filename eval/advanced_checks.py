"""Behavioural comparisons against either independent production tree."""

import importlib.util
import inspect
from math import dist
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image


def advanced_checks(root, eq):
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
            "advanced." + name,
            path,
            str(inspect.getsourcelines(f)[1] if f else 1),
            goal,
            v,
            expected,
        )

    def reject(name, api, goal, call):
        test(name, api, goal, call, "rejected")

    path = ""
    m = module("assets/acting.py")
    sq = [(0, 0), (2, 0), (2, 2), (0, 2)]
    test(
        "turn",
        "inbetween",
        "闭合轮廓反向与错位",
        lambda: m.inbetween(sq, list(reversed(sq)), 0.5) == sq,
    )
    test(
        "anchor",
        "inbetween",
        "形变保留锚点",
        lambda: m.inbetween(sq, [(x + 2, y) for x, y in sq], 0.5, offset=0)[0]
        == (1, 0),
    )
    reject(
        "cross",
        "inbetween",
        "轮廓自交",
        lambda: m.inbetween(sq, [sq[i] for i in [0, 2, 1, 3]], 0.3),
    )
    reject(
        "topology", "inbetween", "轮廓点数不等", lambda: m.inbetween(sq, sq[:3], 0.5)
    )
    reject(
        "collapsed",
        "inbetween",
        "翻转导致中间帧塌缩",
        lambda: m.inbetween(sq, sq, 0.5, offset=2),
    )
    joints = {"root": (0, 0, 0), "arm": (0, 2, 0), "tip": (2, 2, 0)}
    bones = [("root", "arm", 1), ("arm", "tip", 3)]
    test(
        "retarget",
        "retarget",
        "链条位移迁移与长度",
        lambda: m.retarget(joints, bones, (1, 2, 0))["tip"] == (4, 3, 0),
    )
    reject(
        "bone",
        "retarget",
        "缺骨",
        lambda: m.retarget({"root": (0, 0, 0)}, bones, (0, 0, 0)),
    )
    reject(
        "loop",
        "retarget",
        "骨架回环",
        lambda: m.retarget(joints, bones + [("tip", "root", 1)], (0, 0, 0)),
    )
    cue = [(2, 6, "M"), (6, 10, "A")]
    test(
        "closure",
        "mouth",
        "闭唇到开口",
        lambda: m.mouth(cue, 3, 1) == {"M": 1.0} and m.mouth(cue, 8, 1) == {"A": 1.0},
    )
    test(
        "blend",
        "mouth",
        "连续口型交界平衡",
        lambda: m.mouth(cue, 6, 1) == {"M": 0.5, "A": 0.5},
    )
    test("rest", "mouth", "静默回中", lambda: not m.mouth(cue, 14, 1))
    reject("overlap", "mouth", "重叠标注", lambda: m.mouth(cue + [(9, 13, "O")], 8, 1))
    test(
        "skin",
        "skin",
        "校验次表面散射参数",
        lambda: m.skin(None, (-1, 0, 1)),
        "rejected",
    )
    m = module("assets/secondary.py")

    def water(speed=1):
        return list(m.waves(9, 9, 8, 0.1, 0.2, speed, [(0, 4, 4, 1)]))

    test(
        "ripple",
        "waves",
        "冲击按时间传播",
        lambda: water()[0][4][5] == 0 and water()[1][4][5] > 0,
    )
    test(
        "symmetry",
        "waves",
        "中心冲击保持对称",
        lambda: all(z[2][4] == z[4][2] for z in water()),
    )
    reject("cfl", "waves", "拒绝不稳定步长", lambda: water(2))
    reject(
        "edge",
        "waves",
        "固定边界不可施加冲击",
        lambda: list(m.waves(9, 9, 4, 0.1, 0.2, 1, [(1, 0, 3, 1)])),
    )

    def fabric(pins=(0, 1)):
        return list(m.fabric(3, 3, 0.15, pins, 12, 24, wind=(0, 2, -9.8)))

    test(
        "pin",
        "fabric",
        "固定顶点与自由端",
        lambda: fabric()[0][0] == fabric()[-1][0] and fabric()[-1][-1][1] > 0,
    )
    test(
        "edgeLength",
        "fabric",
        "布料结构约束",
        lambda: all(abs(dist(z[7], z[8]) - 0.15) < 0.01 for z in fabric()),
    )
    reject("badPin", "fabric", "锚点越界", lambda: fabric([9]))
    test(
        "tiles",
        "tiles",
        "负坐标区块与固定种子",
        lambda: (-1, -1) in m.tiles(-0.1, -0.1, 10, 0, 2)
        and m.tiles(1, 1, 10, 1, 2)[(0, 0)] == m.tiles(11, 1, 10, 1, 2)[(0, 0)],
    )
    reject("extent", "tiles", "区块尺寸错误", lambda: m.tiles(1, 1, 0, 1, 3))
    m = module("assets/direction.py")
    shot = [(0, 12, "offer", "A", "B", 1), (12, 26, "take", "B", "A", 1)]
    test(
        "story",
        "continuity",
        "保持轴线和动作交接",
        lambda: m.continuity(shot, [("offer", "take")]) == [],
    )
    test(
        "axis",
        "continuity",
        "跨轴帧定位",
        lambda: m.continuity(shot + [(26, 32, "end", "A", "B", -1)], []) == [26],
    )
    reject(
        "cause",
        "continuity",
        "因果错置",
        lambda: m.continuity(shot, [("take", "offer")]),
    )
    reject(
        "cut",
        "continuity",
        "镜段缺口",
        lambda: m.continuity(shot + [(27, 32, "end", "A", "B", 1)], []),
    )
    test(
        "duck",
        "duck",
        "对白前避让后恢复",
        lambda: m.duck(9, [(3, 5)], 2, 2, 0.25)
        == [1.0, 1.0, 0.625, 0.25, 0.25, 0.25, 0.625, 1.0, 1.0],
    )
    reject(
        "range", "duck", "禁用越界语音区间", lambda: m.duck(9, [(3, 10)], 2, 2, 0.25)
    )
    test(
        "response",
        "study",
        "无真实受试者保持待验",
        lambda: m.study([], ["a", "b"])["status"] == "NOT_RUN",
    )
    test(
        "matched",
        "study",
        "按人和条件配对",
        lambda: m.study([("p", "b", 1), ("p", "a", 0)], ["a", "b"])["gains"] == 1,
    )
    reject(
        "partial",
        "study",
        "缺配对不可计胜率",
        lambda: m.study([("a", "b", 1)], ["a", "b"]),
    )
    reject(
        "repeated",
        "study",
        "禁止重复记录",
        lambda: m.study([("p", "b", 1), ("p", "a", 0), ("p", "a", 0)], ["a", "b"]),
    )
    m = module("scripts/conform.py")
    cuts = [[5, 15], [21, 29]]
    test(
        "map",
        "map_events",
        "片源切点映射",
        lambda: m.map_events(30, cuts, {"air": 8, "end": 21}) == {"air": 3, "end": 10},
    )
    reject(
        "outside",
        "map_events",
        "剪掉关键事件",
        lambda: m.map_events(30, cuts, {"end": 15}),
    )
    reject("clip", "map_events", "源出点越界", lambda: m.map_events(25, cuts, {}))
    reject(
        "repeat",
        "map_events",
        "重放导致同一事件不唯一",
        lambda: m.map_events(30, cuts + [[5, 10]], {"air": 9}),
    )
    reject(
        "version",
        "map_events",
        "事件原始帧越界",
        lambda: m.map_events(30, cuts, {"a": 30}),
    )
    test(
        "visible",
        "visible_frames",
        "操作与生效帧分开保留",
        lambda: m.visible_frames(30, cuts, {"go": 8}, {"go": 10}) == {"go": 5},
    )
    reject(
        "split",
        "visible_frames",
        "不允许切断操作与结果",
        lambda: m.visible_frames(30, cuts, {"go": 8}, {"go": 22}),
    )
    reject(
        "unbound",
        "visible_frames",
        "拒绝未绑定画面事件",
        lambda: m.visible_frames(30, cuts, {"go": 8}, {"bad": 9}),
    )
    reject(
        "backwards",
        "visible_frames",
        "画面结果不能提前",
        lambda: m.visible_frames(30, cuts, {"go": 8}, {"go": 7}),
    )
    m = module("assets/farm.py")
    test(
        "shards",
        "partition",
        "负载分配不漏帧",
        lambda: sorted(sum(m.partition([4, 1, 2, 2, 1, 3], 3), [])) == list(range(6)),
    )
    test(
        "weight",
        "partition",
        "优先分派最重任务",
        lambda: [0] in m.partition([9, 1, 1], 2),
    )
    reject("work", "partition", "拒绝无效成本", lambda: m.partition([1, -2], 2))
    with TemporaryDirectory() as td:
        d = Path(td)

        def make():
            for i in range(4):
                Image.new("RGB", (8, 8), (i, 0, 0)).save(d / f"{i:07d}.png")
            return m.receipt(d, "v1", [0, 1, 2, 3], (8, 8))

        test(
            "join",
            "collect",
            "收齐有效分片",
            lambda: len(m.collect([(d, make())], "v1", 4, (8, 8))) == 4,
        )
        reject(
            "stale",
            "collect",
            "拒绝旧版本",
            lambda: m.collect([(d, make())], "v2", 4, (8, 8)),
        )
        reject(
            "dup",
            "collect",
            "拒绝重复帧",
            lambda: m.collect([(d, make()), (d, make())], "v1", 4, (8, 8)),
        )
        reject(
            "absent",
            "collect",
            "拒绝缺片",
            lambda: m.collect([(d, make())], "v1", 5, (8, 8)),
        )

        def broken():
            r = make()
            (d / "0000002.png").write_bytes(b"broken")
            return m.collect([(d, r)], "v1", 4, (8, 8))

        reject("broken", "collect", "拒绝损坏分片", broken)
    m = module("scripts/relight.py")
    test("gain", "factor", "曝光按光圈档数转换", lambda: m.factor(-1) == 0.5)
    reject("nan", "factor", "拒绝非有限曝光值", lambda: m.factor(float("nan")))

    m = module("assets/meshcheck.py")
    tri = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    faces = [(0, 1, 2)]
    test(
        "openMesh", "audit", "三条边界边", lambda: m.audit(tri, faces)["boundary"] == 3
    )
    test(
        "zero",
        "audit",
        "定位退化面",
        lambda: m.audit(tri, [(0, 1, 1)])["degenerate"] == [0],
    )
    test(
        "uv",
        "audit",
        "纹理占比换算",
        lambda: m.audit(tri, faces, [[(0, 0), (1, 0), (0, 1)]], 1024)["texels_per_unit"]
        == 1024,
    )
    test(
        "uvzero",
        "audit",
        "零面积展开",
        lambda: m.audit(tri, faces, [[(0, 0), (0, 0), (0, 0)]], 512)["collapsed_uv"]
        == [0],
    )
    test(
        "flip",
        "audit",
        "相邻反面",
        lambda: m.audit(tri + [(1, 1, 0)], faces + [(1, 2, 3)])["orientation"] == 1,
    )
    reject("index", "audit", "无效几何索引", lambda: m.audit(tri, [(0, 1, 4)]))
    reject("uvlen", "audit", "面与贴图数量不符", lambda: m.audit(tri, faces, [], 256))
    reject(
        "uvsize",
        "audit",
        "非法贴图边长",
        lambda: m.audit(tri, faces, [[(0, 0), (1, 0), (0, 1)]], 0),
    )
    m = module("assets/acting.py")

    def muscle(length):
        return m.belly((1, 2, 3), (1, 2, 3 + length), 0.002, segments=30, sides=24)

    test(
        "origin",
        "belly",
        "首尾附着点不漂移",
        lambda: muscle(0.3)[0][0] == (1, 2, 3) and muscle(0.3)[0][-1] == (1, 2, 3.3),
    )
    test(
        "shorten",
        "belly",
        "收缩后横截面增大",
        lambda: max(p[0] for p in muscle(0.27)[0]) > max(p[0] for p in muscle(0.34)[0]),
    )
    test(
        "closed",
        "belly",
        "封闭曲面各边恰有两个面",
        lambda: all(k == 2 for k in edge_counts(muscle(0.3)[1]).values()),
    )
    reject("volume", "belly", "体积必须为正", lambda: m.belly((0, 0, 0), (1, 0, 0), 0))
    reject("tendon", "belly", "附着点不能重合", lambda: muscle(0))


def edge_counts(faces):
    from collections import Counter

    return Counter(
        tuple(sorted((a, b))) for tri in faces for a, b in zip(tri, tri[1:] + tri[:1])
    )
