"""Production components: sound and image comparisons always use real local files."""

import importlib.util
import json
import math
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont


def toolkit_checks(root, d, command, eq):
    fixed = d / "fixed.mp4"
    d = d / "kit"
    d.mkdir()

    def load(file):
        p = root / file
        if p.is_file():
            spec = importlib.util.spec_from_file_location(p.stem, p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod

    def test(key, line, goal, fn, expected=True):
        try:
            actual = fn() if (root / file).is_file() else "missing"
        except (ValueError, FileExistsError, IndexError) as e:
            actual = type(e).__name__
        eq("kit." + key, file, str(line), goal, actual, expected)

    file = "assets/response.mjs"
    results = {}
    if (root / file).is_file():
        data = command(
            "node", Path(__file__).with_name("response_checks.mjs"), root / file
        )
        data.check_returncode()
        results = json.loads(data.stdout)
    checks = dict(
        turn=(29, "折返保留速度"),
        single=(38, "单项零延迟"),
        deadline=(38, "预留阅读窗"),
        impossible=(38, "拒绝负时间窗"),
        reverse=(50, "在途反向无跳变"),
        reduce=(50, "动态更改减少动态即停"),
        direct=(50, "减少动态直达"),
        stop=(50, "解绑清理"),
    )
    for damping in [0.4, 1, 2]:
        for key, desc in [
            ("start", "初始条件"),
            ("settle", "收敛"),
            ("velocity", "速度与差分一致"),
        ]:
            checks[key + str(damping)] = 2, desc + f" 阻尼比 {damping}"
    for key, (line, goal) in checks.items():
        test(key, line, goal, lambda: results.get(key))

    file = "assets/kinetics.py"
    k = load(file)
    test("end", 8, "平滑端点", lambda: [k.smooth(t) for t in [-1, 0.5, 2]], [0, 0.5, 1])

    def uniform():
        curve = k.rail([(0, 0), (0, 0), (0, 0), (10, 0)])
        return max(abs(curve(i / 10)[0] - i) for i in range(11)) < 0.001

    def immutable():
        points = [[0, 0], [1, 0], [2, 1], [2, 2]]
        curve = k.rail(points)
        before = curve(0.5)
        points[1][0] = 500
        return before == curve(0.5)

    test("frozen", 13, "控制点变更不串帧", immutable)
    test("arc", 13, "非匀速参数曲线按弧长取样", uniform)
    test("fixed", 13, "静止轨道", lambda: k.rail([(1, 2, 3)] * 4)(0.3) == (1, 2, 3))
    test(
        "badrail",
        13,
        "拒绝混合维度",
        lambda: k.rail([(0, 1)] * 3 + [(0, 1, 2)]),
        "ValueError",
    )
    test(
        "loop",
        54,
        "相位首尾连续",
        lambda: abs(k.field(5)(-0.2) - k.field(5)(0.8)) < 1e-10,
    )
    test(
        "seed",
        54,
        "稳定种子且不同对象不同",
        lambda: k.field(1)(0.5) == k.field(1)(0.5) != k.field(2)(0.5),
    )

    def simulate():
        return list(k.chain([(0, 0), (10, 0), (20, 0)], lambda t: (t, 0), 60))

    test("anchor", 72, "锚点跟随输入", lambda: simulate()[-1][0] == (0.5, 0))
    test(
        "links",
        72,
        "最大长度误差低于0.01",
        lambda: max(
            abs(math.dist(a, b) - 10)
            for row in simulate()
            for a, b in zip(row, row[1:])
        )
        < 0.01,
    )
    test(
        "replay",
        72,
        "固定步长可回放",
        lambda: simulate() == simulate() and simulate()[12][2][1] > 0,
    )
    test(
        "collapse",
        72,
        "拒绝重合链节",
        lambda: list(k.chain([(0, 0)] * 2, lambda t: (0, 0), 1)),
        "ValueError",
    )

    file = "assets/studio.py"
    studio = load(file)
    # Ordinary Python probes validate inputs only. Blender smoke is a separate job.
    test(
        "optics",
        49,
        "非摄像机不可调焦",
        lambda: studio.lens(
            type("Mesh", (), dict(type="MESH"))(), (0, 0, 1), (0, 0, 0)
        ),
        "ValueError",
    )
    test(
        "grain",
        4,
        "拒绝越界粗糙度",
        lambda: studio.surface("x", (1, 0, 0), 1.1),
        "ValueError",
    )
    test(
        "light",
        63,
        "拒绝负功率",
        lambda: studio.softbox(None, None, None, -1, 1),
        "ValueError",
    )

    file = "assets/plates.py"
    p = load(file)
    canvas = Image.new("RGBA", (96, 64), "black")
    ink = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    test("nested", 13, "内部框相交", lambda: p.intersects((3, 4, 8, 9), (0, 0, 10, 10)))
    test(
        "touch",
        13,
        "共边不算重叠",
        lambda: not p.intersects((0, 0, 5, 5), (0, 5, 5, 10)),
    )

    def place():
        occupied = [(0, 0, 28, 64)]
        result = p.label(
            ink, "A", font, [(5, 5), (40, 5)], (0, 0, 96, 64), occupied, "white"
        )
        return result is not None and result[0] >= 28 and len(occupied) == 2

    test("label", 17, "首选位置被占，避让后预留", place)
    test(
        "overflow",
        17,
        "无位置显式返回空",
        lambda: p.label(ink, "AA", font, [(92, 54)], (0, 0, 96, 64), [], "white")
        is None,
    )

    def alpha():
        base = Image.new("RGBA", (2, 2), "black")
        layer = Image.new("RGBA", (2, 2), (255, 0, 0, 128))
        mask = Image.new("L", (2, 2), 128)
        return (
            p.composite(base, layer, mask).getpixel((0, 0)) == (64, 0, 0, 255)
            and layer.getpixel((0, 0))[3] == 128
        )

    test("mask", 37, "遮罩乘以原始透明度，保留源图层", alpha)
    test(
        "clip",
        51,
        "拒绝混音削顶",
        lambda: p.impacts(d / "bad.wav", 80, [(0, 0.8, 0.01, 1)] * 2),
        "ValueError",
    )
    wav, video = d / "click.wav", d / "timed.mp4"

    def draw(i, t):
        return Image.new("RGB", (96, 64), "black" if t < 0.5 else "white")

    def render():
        p.impacts(wav, 48000, [(24000, 0.9, 0.01, 99)])
        p.movie(video, (96, 64), 24, 24, draw, wav)
        return (
            command(
                sys.executable,
                "-B",
                root / "scripts/verify_video.py",
                video,
                "--frames",
                "24",
                "--fps",
                "24",
                "--duration",
                "1",
                "--video-duration",
                "1",
                "--cfr",
                "--size",
                "96x64",
                "--audio",
                "present",
                "--decode",
            ).returncode
            == 0
        )

    test("encode", 78, "实际声画编码并全量解码", render)

    def decoded_step():
        raw = command(
            "ffmpeg",
            "-v",
            "error",
            "-i",
            video,
            "-vf",
            "scale=1:1,format=gray",
            "-f",
            "rawvideo",
            "-",
        )
        return raw.returncode == 0 and [
            i for i, x in enumerate(raw.stdout) if x > 128
        ] == list(range(12, 24))

    test("visual", 78, "解码验证亮帧从第12帧开始", decoded_step)
    test(
        "pcm",
        78,
        "拒绝音画长度差",
        lambda: p.movie(d / "long.mp4", (96, 64), 24, 25, draw, wav),
        "ValueError",
    )
    test(
        "size",
        78,
        "拒绝隐式缩放",
        lambda: p.movie(d / "bad.mp4", (100, 64), 24, 24, draw),
        "ValueError",
    )
    test("atomic", 78, "失败无半成品", lambda: not (d / "bad.mp4").exists())
    test(
        "replace",
        78,
        "不覆盖成品",
        lambda: p.movie(video, (96, 64), 24, 24, draw),
        "FileExistsError",
    )

    def silent():
        v = d / "fraction.mp4"
        p.movie(v, (96, 64), "30000/1001", 30, draw)
        return (
            command(
                sys.executable,
                "-B",
                root / "scripts/verify_video.py",
                v,
                "--audio",
                "absent",
                "--frames",
                "30",
                "--fps",
                "30000/1001",
                "--cfr",
                "--decode",
            ).returncode
            == 0
        )

    test("silent", 78, "分数帧率无声出口", silent)

    file = "scripts/trace_review.py"
    tr = load(file)
    safe = [0, 0, 100, 100]
    rows = [
        dict(frame=i, id="a", box=[x, 0, x + 10, 10])
        for i, x in enumerate([0, 2, 4, 6, 20])
    ]
    test(
        "velocityPeak",
        26,
        "突变定位",
        lambda: tr.trace(rows, safe)["peaks"]["a"]["jerk"],
        {"frame": 4, "value": 12},
    )
    test(
        "constant",
        26,
        "匀速无加速度",
        lambda: tr.trace(rows[:4], safe)["peaks"]["a"]["acceleration"]["value"],
        0,
    )
    test(
        "gap",
        26,
        "对象消失后不跨段差分",
        lambda: "speed" not in tr.trace(rows[::2], safe)["peaks"].get("a", {}),
    )
    test(
        "collision",
        26,
        "遮挡面积",
        lambda: tr.trace(rows + [dict(frame=2, id="b", box=[9, 0, 19, 10])], safe)[
            "overlaps"
        ],
        [[2, "a", "b", 50]],
    )
    test(
        "safe",
        26,
        "越界定位",
        lambda: tr.trace(rows, [0, 0, 20, 100])["outside"],
        [[4, "a"]],
    )
    test(
        "duplicate",
        26,
        "拒绝同帧重复身份",
        lambda: tr.trace(rows * 2, safe),
        "ValueError",
    )
    test(
        "sync",
        75,
        "AAC实际起音距切点小于2毫秒",
        lambda: abs(tr.transient(video, 12, 0.12)["offset_ms"]) < 2,
    )
    test(
        "late",
        75,
        "提前两帧检查得到约83毫秒迟到",
        lambda: abs(tr.transient(video, 10, 0.12)["offset_ms"] - 83.333) < 2,
    )

    def silence():
        mute = d / "mute.wav"
        clip = d / "mute.mp4"
        p.impacts(mute, 48000, [])
        p.movie(clip, (96, 64), 24, 24, draw, mute)
        report = tr.transient(clip, 12, 0.12)
        return report["onset_s"] is None and report["offset_ms"] is None

    test("null", 75, "真实静音轨无起音及偏移", silence)
    test(
        "early",
        75,
        "滞后两帧检查得到负偏移",
        lambda: abs(tr.transient(video, 14, 0.12)["offset_ms"] + 83.333) < 2,
    )

    file = "scripts/motion_review.py"
    raw = bytes((255, 0, 0)) * 96 * 64 * 12 + bytes((0, 130, 0)) * 96 * 64 * 12
    color = d / "isoluma.mkv"
    import subprocess

    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-s",
            "96x64",
            "-pix_fmt",
            "rgb24",
            "-r",
            "24",
            "-i",
            "-",
            "-c:v",
            "ffv1",
            str(color),
        ],
        input=raw,
        check=True,
        timeout=30,
    )

    def peaks(v):
        r = command(sys.executable, "-B", root / file, v, "--color")
        return (
            [p["frame"] for p in json.loads(r.stdout)["peaks"]]
            if not r.returncode
            else "unsupported"
        )

    test("color", 75, "近等亮换色定位", lambda: peaks(color), [12])
    test("still", 75, "静帧无颜色峰", lambda: peaks(fixed), [])

    file = "assets/shot.py"
    shot = load(file)

    def topology():
        from collections import Counter

        v, faces = shot.revolve([(1, 0), (1, 1), (0.7, 1), (0.7, 0)], 16)
        edges = Counter(
            (a, b) for face in faces for a, b in zip(face, face[1:] + face[:1])
        )
        return len(v) == len(faces) == 64 and all(
            n == edges[b, a] == 1 for (a, b), n in edges.items()
        )

    test("closed", 7, "闭合旋转件共享接缝，每条边两侧绕序相反", topology)
    test(
        "profile",
        7,
        "拒绝退化边",
        lambda: shot.revolve([(1, 0), (1, 0), (1, 1)]),
        "ValueError",
    )
    test(
        "framefit",
        37,
        "焦距翻倍仍保持中心层构图",
        lambda: shot.distance(2, 0.5, 100) == 2 * shot.distance(2, 0.5, 50),
    )
    test(
        "axis",
        46,
        "越轴可被定位",
        lambda: shot.side((0, 0), (1, 0), (0, 1))
        == -1 * shot.side((0, 0), (1, 0), (0, -1))
        != 0,
    )
    test(
        "axis_zero",
        46,
        "轴线重合不冒充方向",
        lambda: shot.side((0, 0), (0, 0), (0, 1)),
        "ValueError",
    )
    test(
        "key_motion",
        55,
        "触底前留隙，停留后复位，不穿过下止点",
        lambda: shot.press(0.99, 0.4, 1, 1.2)
        < 1
        == shot.press(1, 0.4, 1, 1.2)
        == shot.press(1.1, 0.4, 1, 1.2)
        and min(shot.press(t / 100, 0.4, 1, 1.2) for t in range(121, 200)) < 0
        and max(shot.press(t / 100, 0.4, 1, 1.2) for t in range(300)) <= 1
        and abs(shot.press(3, 0.4, 1, 1.2)) < 0.001,
    )
    test(
        "order", 55, "拒绝倒置触底时刻", lambda: shot.press(0, 1, 0.5, 2), "ValueError"
    )
    test(
        "stems",
        73,
        "瞬态与余响同源、可独立混合并可重放",
        lambda: shot.contact(17, 0.1, 800) == shot.contact(17, 0.1, 800)
        and len(shot.contact(17, 0.1, 800)[0]) == 4800
        and shot.contact(17, 0.1, 800)[0] == shot.contact(17, 0.1, 350)[0]
        and shot.contact(17, 0.1, 800)[1] != shot.contact(17, 0.1, 350)[1],
    )
    test(
        "nyquist",
        73,
        "拒绝混叠的共振频率",
        lambda: shot.contact(17, 0.1, 22000),
        "ValueError",
    )

    def stereo():
        import wave
        import struct

        dest = d / "pan.wav"
        shot.stem(dest, 4, [(1, [1], 0.5, -1), (2, [1], 0.5, 1)], rate=44100)
        with wave.open(str(dest), "rb") as wav:
            return (
                wav.getframerate() == 44100
                and wav.getnchannels() == 2
                and struct.unpack("<8h", wav.readframes(4))
                == (0, 0, 16384, 0, 0, 16384, 0, 0)
            )

    test("pan", 102, "变采样率仍按目标采样点分离左右声道", stereo)
    test(
        "tail",
        102,
        "拒绝截断尾音",
        lambda: shot.stem(d / "cut.wav", 2, [(1, [1, 1], 1, 0)]),
        "ValueError",
    )
    test(
        "stem_clip",
        102,
        "拒绝叠加削顶",
        lambda: shot.stem(d / "hot.wav", 2, [(1, [1], 1, 0)] * 2),
        "ValueError",
    )
    file = "assets/studio.py"

    def studio_test(key, method, line, goal, *args, **kwargs):
        fn = getattr(studio, method, None)
        test(
            key,
            line,
            goal,
            lambda: fn(*args, **kwargs) if fn else "missing",
            "ValueError",
        )

    studio_test("strip", "strip", 76, "拒绝退化条灯", None, None, None, 1, 2, 0)
    studio_test(
        "brush",
        "brushed",
        86,
        "拒绝无穷纹理尺度",
        "m",
        (0.5,) * 3,
        stretch=(2, 2, math.inf),
    )
    studio_test("projection", "framing", 114, "不能用空地标确认入画", None, None, {})
    studio_test("bevel", "turned", 135, "拒绝负倒角", None, "t", [], None, bevel=-1)
    studio_test(
        "maps",
        "textured",
        159,
        "丢失数值图停止建材质",
        "m",
        video,
        normal=d / "lost.png",
    )

    file = "assets/shot.py"

    def stop():
        if not hasattr(shot, "press"):
            return False
        import inspect

        if "hard_stop" not in inspect.signature(shot.press).parameters:
            return False
        samples = [
            shot.press(i / 100, 0.3, 1, 1.1, hard_stop=True) for i in range(110, 190)
        ]
        return (
            samples[0] == 1
            and samples[-1] == 0
            and min(samples) == 0
            and samples == sorted(samples, reverse=True)
        )

    test("hard_stop", 55, "有上限位时首次复位后保持在原位", stop)
