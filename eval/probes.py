"""Executable checks. Load only a trusted local skill in an isolated checkout."""

import argparse
from fractions import Fraction
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml
from fixtures import build, encode, signal
from motion_checks import motion_checks
from toolkit_checks import toolkit_checks
from perception_checks import perception_checks
from production_checks import production_checks
from workflow_checks import workflow_checks
from advanced_checks import advanced_checks
from studio_checks import studio_checks
from optics_checks import optics_checks
from ensemble_checks import ensemble_checks
from crossing_checks import crossing_checks
from crew_checks import crew_checks
from sequence_checks import sequence_checks

HERE = Path(__file__).resolve().parent
CLOCK = "assets/frame-clock.mjs"
VIDEO = "scripts/verify_video.py"
ENTRY = "SKILL.md"
UI = "agents/openai.yaml"


def command(*args):
    return subprocess.run(args, capture_output=True, timeout=45)


def check(root):
    results = {}

    def save(key, file, lines, goal, ok, actual, expected):
        if key in results:
            raise ValueError("duplicate probe " + key)
        results[key] = dict(
            file=file,
            lines=lines,
            goal=goal,
            ok=bool(ok),
            actual=actual,
            expected=expected,
        )

    def eq(key, file, lines, goal, actual, expected):
        save(key, file, lines, goal, actual == expected, actual, expected)

    body = (root / ENTRY).read_text(encoding="utf8")
    meta = yaml.safe_load(body.split("---", 2)[1])
    ui = yaml.safe_load((root / UI).read_text(encoding="utf8"))["interface"]
    eq("meta.name", ENTRY, "2", "注册名", meta["name"], "code-to-animation")
    eq(
        "meta.keys",
        ENTRY,
        "1-4",
        "无未知头字段",
        sorted(
            set(meta)
            - {
                "name",
                "description",
                "allowed-tools",
                "license",
                "metadata",
                "compatibility",
            }
        ),
        [],
    )
    eq(
        "meta.desc",
        ENTRY,
        "3",
        "描述长度 51…1024",
        51 <= len(meta["description"]) <= 1024,
        True,
    )
    eq(
        "meta.size",
        ENTRY,
        "1-38",
        "入口不超过 500 行",
        len(body.splitlines()) <= 500,
        True,
    )
    eq("meta.checklist", ENTRY, "36-38", "交付检查项", "- [ ]" in body, True)
    for n, field in enumerate(
        ("display_name", "short_description", "default_prompt"), 2
    ):
        eq("meta." + field, UI, str(n), "界面字段非空", bool(ui[field].strip()), True)
    eq(
        "meta.invocation",
        UI,
        "4",
        "默认调用目标",
        "$" + meta["name"] in ui["default_prompt"],
        True,
    )
    pages = [root / ENTRY, *sorted((root / "references").glob("*.md"))]
    for page in pages:
        name = str(page.relative_to(root))
        missing = []
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf8")):
            if link.startswith(("https://", "http://")):
                continue
            path, _, anchor = link.partition("#")
            dest = (page.parent / path).resolve() if path else page
            if not dest.is_relative_to(root) or not dest.is_file():
                missing.append(link)
            elif anchor and anchor not in re.findall(
                r"^#+ (.+)$", dest.read_text(encoding="utf8"), re.M
            ):
                missing.append(link)
        eq("links." + page.stem, name, "1", "本地路径与标题锚点", missing, [])
        if page != root / ENTRY:
            eq(
                "load." + page.stem,
                ENTRY,
                "20-32",
                "入口可达 " + name,
                "](" + name + ")" in body,
                True,
            )
    eq(
        "meta.asset",
        "references/implementation-patterns.md",
        "14",
        "帧时钟可发现",
        "../" + CLOCK
        in (root / "references/implementation-patterns.md").read_text(encoding="utf8"),
        True,
    )
    eq(
        "meta.executable",
        VIDEO,
        "1",
        "脚本可执行",
        os.access(root / VIDEO, os.X_OK),
        True,
    )
    bridge = "scripts/openfilm_mcp.py"
    entry = root / bridge
    if entry.is_file():
        spec = importlib.util.spec_from_file_location("openfilm_bridge", entry)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            _, params = module.launch(work, "open", {})
            eq("openfilm.root", bridge, "20-32", "锁定绝对工程目录",
               params, {"project": str(work.resolve())})
            for key, tool, data in [
                ("missing", "film_render", {}),
                ("redirect", "open", {"project": "another"}),
                ("shape", "edit_file", []),
            ]:
                try:
                    module.launch(work, tool, data)
                except ValueError:
                    refused = True
                else:
                    refused = False
                eq("openfilm." + key, bridge, "20-32", "在启动前拒绝 " + key, refused, True)
        sanitize = getattr(module, "redact", None)
        eq("openfilm.redact", bridge, "45-46", "保留诊断并遮盖访问参数",
           sanitize("failed ?key=test&to=here&KEY=end") if sanitize else "missing",
           "failed ?key=[redacted]&to=here&KEY=[redacted]")
        cfg = dict(enabled=True, transport={"type": "stdio"},
                   enabled_tools=["film_look", "film_render"], disabled_tools=["film_render"])
        eq("openfilm.permissions", bridge, "35-42", "保留工具限制",
           sorted(module.allowed(cfg)), ["film_look"])
    else:
        eq("openfilm.root", bridge, "20-32", "锁定绝对工程目录", "missing", "available")
    node = command("node", HERE / "clock.mjs", root / CLOCK)
    if node.returncode:
        raise RuntimeError(node.stderr.decode())
    for key, lines, goal, ok, actual, expected in json.loads(node.stdout):
        save(key, CLOCK, lines, goal, ok, actual, expected)

    spec = importlib.util.spec_from_file_location("video", root / VIDEO)
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)

    def test(key, loc, desc, actual, expected):
        eq("video." + key, VIDEO, loc, desc, actual, expected)

    for key, fn, value, loc in [
        ("nan", v.positive_number, "nan", "12-19"),
        ("infinity", v.positive_number, "inf", "12-19"),
        ("negative", v.positive_number, "-1", "12-19"),
        ("unparsable", v.positive_number, "a", "12-19"),
        ("zero", v.frame_rate, "0", "22-29"),
        ("ratio", v.frame_rate, "1/0", "22-29"),
        ("shape", v.dimensions, "96", "32-39"),
        ("width", v.dimensions, "0x64", "32-39"),
    ]:
        try:
            fn(value)
            refused = False
        except argparse.ArgumentTypeError:
            refused = True
        test(key, loc, "拒绝 " + value, refused, True)
    test(
        "rational", "22-29", "保留有理数", str(v.frame_rate("30000/1001")), "30000/1001"
    )
    test("unknown", "55-59", "缺时长不伪造", v.reported_duration("N/A"), None)
    for key, args, word in [
        ("tool", ["/no-such-ffprobe-eval"], "PATH"),
        ("exit", [sys.executable, "-c", "raise SystemExit(3)"], "exit status 3"),
        ("strict", [sys.executable, "-c", "import sys;sys.stderr.write('bad')"], "bad"),
    ]:
        try:
            msg = v.run_capture(args, strict=True)
        except ValueError as exc:
            msg = str(exc)
        test(key, "42-52", "工具失败可诊断 " + word, word in msg, True)
    for key, pts, base, last, wanted in [
        ("one", [0], "1/1000", None, "at least two"),
        ("timebase", [0, 42], None, None, "unavailable"),
        ("coarse", [0, 1], "1/10", None, "too coarse"),
        ("missing", [0, None], "1/1000", None, "timestamp"),
        ("reverse", [0, 42, 41], "1/1000", None, "frame 2"),
        ("duplicate", [0, 42, 42], "1/1000", None, "frame 2"),
        ("drift", [0, 42, 85], "1/1000", None, "frame 2"),
        ("rounding", [0, 42, 83, 125], "1/1000", 42, None),
        ("offset", [501, 542, 584, 626], "1/1000", 41, None),
        ("tail", [0, 42], "1/1000", 50, "final frame"),
    ]:
        frames = [{"pts": n} for n in pts]
        frames[-1]["pkt_duration"] = last
        problem = v.cadence_error(frames, Fraction(24), base)
        save(
            "video." + key,
            VIDEO,
            "71-102",
            "PTS " + str(pts),
            problem is None if wanted is None else wanted in (problem or ""),
            problem,
            wanted,
        )
    from unittest.mock import patch

    cover = {"codec_type": "video", "disposition": {"attached_pic": 1}}
    real = {"codec_type": "video", "width": 96, "height": 64, "avg_frame_rate": "24"}
    for label, streams, want in [
        ("cover", [cover], ["no video stream was found"]),
        ("select", [cover, real], []),
        ("noduration", [real], ["video duration: not reported by ffprobe"]),
    ]:
        args = argparse.Namespace(
            path=root / VIDEO,
            size=(96, 64),
            fps=None,
            frames=None,
            cfr=False,
            decode=False,
            duration=None,
            video_duration=1 if label == "noduration" else None,
            duration_tolerance=None,
            audio=None,
            video_codec=None,
            pixel_format=None,
        )
        with patch.object(
            v, "run_capture", return_value=json.dumps({"streams": streams})
        ):
            test(label, "117-169", label, v.verify(args)[1], want)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp).resolve()
        build(d)
        clip = d / "one.mp4"

        def cli(key, loc, goal, args, want, path=clip):
            res = command(sys.executable, "-B", root / VIDEO, path, *args.split())
            if res.returncode == 2:
                actual = res.stderr.decode().strip().splitlines()[-1]
            else:
                out = json.loads(res.stdout)
                actual = "pass" if out["ok"] else " ".join(out["errors"])
            actual = re.sub(
                r"0x[0-9a-fA-F]{6,}", "<addr>", actual.replace(str(d), "<fixture>")
            )
            code = 0 if want == "pass" else (2 if want.startswith("error:") else 1)
            save(
                "video." + key,
                VIDEO,
                loc,
                goal,
                res.returncode == code and want in actual,
                actual,
                want,
            )
            return out["actual"] if res.returncode == 0 else {}

        for key, args, error in [
            ("orphan", "--duration-tolerance 0.1", "--duration-tolerance"),
            ("count", "--frames 0", "--frames"),
            ("nofps", "--cfr", "--cfr"),
        ]:
            cli(key, "210-215", args, args, "error: " + error)
        cli("path", "109-110", "缺文件", "", "local video", d / "missing")
        cli("audioonly", "117-126", "仅音频", "", "no video", d / "hit.wav")
        (d / "bad.mp4").write_bytes(b"invalid")
        cli("corrupt", "112-115", "无效容器", "", "ffprobe", d / "bad.mp4")
        contract = (
            "--size 96X64 --fps 24 --cfr --duration 2 --video-duration 2 --frames 48 "
            "--audio absent --video-codec h264 --pixel-format yuv420p --decode"
        )
        got = cli("valid", "105-192", "无声完整规格", contract, "pass")
        test("decode", "184-189", "确实解码", got.get("decoded"), True)
        for key, loc, args, want in [
            ("size", "147-156", "--size 64x96", "size:"),
            ("fps", "147-156", "--fps 25", "average fps:"),
            ("sound", "147-156", "--audio present", "audio:"),
            ("codec", "147-156", "--video-codec hevc", "video codec:"),
            ("pixel", "147-156", "--pixel-format rgba", "pixel format:"),
            ("duration", "158-171", "--duration 2.1", "duration:"),
            ("tolerance", "158-171", "--duration 2.1 --duration-tolerance 0.1", "pass"),
            ("track", "158-171", "--video-duration 1.9", "video duration:"),
            ("frames", "173-177", "--frames 47", "frame count:"),
        ]:
            cli(key, loc, args, args, want)
        encode(d / "long.mp4", (signal(i) for i in range(12)), audio=d / "hit.wav")
        cli(
            "mux",
            "128-156",
            "有声分轨",
            "--audio present --duration 1 --video-duration 0.5 --decode",
            "pass",
            d / "long.mp4",
        )
        cli(
            "short",
            "158-171",
            "容器掩盖短画",
            "--duration 1 --video-duration 1",
            "video duration:",
            d / "long.mp4",
        )
        cli(
            "mute",
            "147-156",
            "要求无声却有轨",
            "--audio absent",
            "audio:",
            d / "long.mp4",
        )
        # A valid average does not imply valid local spacing. Build an actual 43 ms interval.
        for bad in (False, True):
            path = d / ("jump.mp4" if bad else "rounded.mp4")
            expr = r"settb=1/1000,setpts=round(N*1000/24)"
            if bad:
                expr += r"+if(eq(N\,1)\,-1\,if(eq(N\,2)\,1\,0))"
            cmd = command(
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=96x64:r=24:d=1",
                "-vf",
                expr,
                "-c:v",
                "libx264",
                "-bf",
                "0",
                "-enc_time_base",
                "1/1000",
                "-fps_mode",
                "passthrough",
                "-video_track_timescale",
                "1000",
                path,
            )
            if cmd.returncode:
                raise RuntimeError(cmd.stderr.decode())
            pts = [f["pts"] for f in v.read_frames(path, 0)]
            expected = [0, 41, 84, 125] if bad else [0, 42, 83, 125]
            if pts[:4] != expected:
                raise ValueError(f"unexpected fixture PTS {pts[:4]}")
            cli(
                "jitter" if bad else "grid",
                "90-101",
                f"24fps 1/1000 PTS {expected}",
                "--fps 24 --cfr --frames 24 --decode",
                "frame cadence:" if bad else "pass",
                path,
            )
        for name, expected in [("one", [1, 1, 1]), ("two", [1, 2, 1])]:
            path = d / (name + ".mp4")
            cli(
                "pair." + name,
                "173-189",
                "同规格对照片 " + name,
                contract,
                "pass",
                path,
            )
            pixels = command(
                "ffmpeg",
                "-v",
                "error",
                "-i",
                path,
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            )
            pixels.check_returncode()
            values = [
                sum(pixels.stdout[(i * 64 + 32) * 96 + x] > 128 for x in [28, 68])
                for i in [23, 24, 25]
            ]
            eq(
                "pair." + name,
                "references/finished-review.md",
                "8-13",
                "解码亮窗数 f23…25",
                values,
                expected,
            )
        motion_checks(root, d, command, eq)
        toolkit_checks(root, d, command, eq)
        sequence_checks(root, d, command, eq)
        perception_checks(root, d, eq)
        production_checks(root, eq)
        workflow_checks(root, eq)
        advanced_checks(root, eq)
        studio_checks(root, eq)
        optics_checks(root, eq)
        ensemble_checks(root, eq)
        crossing_checks(root, eq)
        crew_checks(root, eq)
    return results
