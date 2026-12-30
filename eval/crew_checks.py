"""Exercise the same handoff interface against two trusted snapshots."""

import importlib.util
import inspect
import tempfile
from pathlib import Path


def crew_checks(root, eq):
    path = "assets/crew.py"
    m = None
    if (root / path).is_file():
        spec = importlib.util.spec_from_file_location("crew", root / path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)

    def test(key, name, goal, run, want="reject"):
        f = getattr(m, name, None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp)
                for file in ("shared", "hands", "walk", "extra"):
                    (p / file).write_text(file)
                result = run(p) if f else "missing"
        except ValueError:
            result = "reject"
        eq(
            "crew." + key,
            path,
            str(inspect.getsourcelines(f)[1] if f else 1),
            goal,
            result,
            want,
        )

    def make(p, owners=None):
        return m.freeze(
            p,
            ["shared"],
            owners if owners is not None else {"a": ["hands"], "b": ["walk"]},
        )

    def exercise(p, kind):
        card = make(p)
        (p / "hands").write_text("v2")
        slips = [m.sign(p, card, k) for k in ("a", "b")]
        if kind == "drop":
            slips.pop()
        if kind == "dup":
            slips[1] = slips[0]
        if kind == "late":
            (p / "hands").write_text("v3")
        if kind == "fixed":
            (p / "shared").write_text("edit")
        if kind == "mix":
            slips[0]["contract"] = "other"
        if kind == "reassign":
            card["owners"]["a"] = ["extra"]
        if kind == "missing":
            (p / "hands").unlink()
        return m.verify(p, card, slips)

    for key, goal in [
        ("drop", "缺一位交付"),
        ("dup", "同人重复冒充完整交付"),
        ("late", "签收后内容改变"),
        ("fixed", "只读文件被改"),
        ("mix", "跨工程旧票"),
        ("reassign", "换掉文件归属"),
        ("missing", "签收后文件丢失"),
        ("ok", "双人独立文件合片核验"),
    ]:
        test(
            key,
            "verify",
            goal,
            lambda p: exercise(p, key),
            True if key == "ok" else "reject",
        )
    test(
        "duplicate",
        "freeze",
        "多人编辑同一文件",
        lambda p: make(p, {"a": ["hands"], "b": ["hands"]}),
    )
    test("locked", "freeze", "编辑冻结文件", lambda p: make(p, {"a": ["shared"]}))
    test("empty", "freeze", "空分工", lambda p: make(p, {}))
    test("alias", "freeze", "非规范路径", lambda p: make(p, {"a": ["./walk"]}))
    test("foreign", "sign", "未分配角色", lambda p: m.sign(p, make(p), "other"))
    test(
        "single",
        "verify",
        "单人持有多个文件",
        lambda p: (lambda card: m.verify(p, card, [m.sign(p, card, "a")]))(
            make(p, {"a": ["hands", "walk"]})
        ),
        True,
    )
