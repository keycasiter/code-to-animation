#!/usr/bin/env python3
"""Local evaluation. No network or model requests. Python 3.10+."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import zipfile

sys.dont_write_bytecode = True
from probes import check, HERE, ENTRY, UI  # noqa: E402

FILES = {
    "core": ENTRY,
    "ui": UI,
    **{
        k: f"references/{v}.md"
        for k, v in dict(
            kit="toolkit",
            cast="production-guide",
            workflow="workflow",
            advanced="advanced",
            realtime="realtime",
            optics="optics",
            ensemble="ensemble",
            craft="anti-slop",
            tech="production-techniques",
            shot="shot-design",
            plan="creative-plan",
            direction="shot-design",
            space="spatial-motion",
            impl="implementation-patterns",
            frame="frame-rendering",
            review="finished-review",
        ).items()
    },
}
TRIALS = ("normal", "boundary", "holdout")
FIRST_READ = {"shot.first", "direction.cause"}
CREATIVE = {
    "intercept",
    "crossing",
    "optic",
    "flight",
    "post",
    "advanced",
    "handoff",
    "performance",
    "mechanism",
    "style",
    "direction",
    "perception",
    "layout",
    "edit",
    "grid",
    "space",
    "data",
    "loop",
    "web",
    "both",
    "sim",
    "mix",
    "voice",
    "transfer",
    "alpha",
}
SUITE = [
    "run.py",
    "probes.py",
    "clock.mjs",
    "motion_checks.py",
    "sequence_checks.py",
    "blind.py",
    "first_read.py",
    "ballot.html",
    "review_server.py",
    "response_checks.mjs",
    "toolkit_checks.py",
    "perception_checks.py",
    "production_checks.py",
    "workflow_checks.py",
    "advanced_checks.py",
    "studio_checks.py",
    "optics_checks.py",
    "ensemble_checks.py",
    "crossing_checks.py",
    "maturity.py",
    "round_review.py",
    "mastering_smoke.py",
    "studio_checks.mjs",
    "planar_smoke.py",
    "exchange_smoke.py",
    "mesh_smoke.py",
    "flex_smoke.py",
    "dynamics_smoke.py",
    "studio_smoke.py",
    "cast_smoke.py",
    "fixtures.py",
    "cases.tsv",
    "rubric.tsv",
    "protocol.md",
    "baseline.json",
    "required.json",
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items):
    d = {}
    for k, v in items:
        require(k not in d, f"duplicate key {k}")
        d[k] = v
    return d


def read(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def dump(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)
        f.write("\n")


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def inventory(root):
    return {
        p.relative_to(root).as_posix(): digest(p)
        for p in sorted(root.rglob("*"))
        if p.is_file()
        and not set(p.relative_to(root).parts)
        & {".git", "__pycache__", ".github", "eval", ".DS_Store", "AGENTS.md"}
    }


def table(name, width):
    with (HERE / name).open(encoding="utf8") as f:
        rows = list(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE))[1:]
    for i, row in enumerate(rows, 2):
        require(len(row) == width and all(x.strip() for x in row), f"{name}:{i}")
    return unique((k, rest) for k, *rest in rows)


def catalog():
    cases = table("cases.tsv", 3)
    atoms = table("rubric.tsv", 7)
    groups = defaultdict(list)
    for key, (lines, case, evidence, goal, bad, stretch) in atoms.items():
        require(key.split(".")[0] in FILES and case in cases, key)
        require(len({goal, bad, stretch}) == 3, key + " anchors")
        groups[case].append(key)
    require(set(groups) == set(cases), "unused case")
    return cases, atoms, groups


def template(source, suite, groups):
    return dict(
        source=source,
        suite=suite,
        runs={
            case + "." + trial: dict(
                model="",
                environment="",
                prompt="",
                seed="",
                input="",
                artifact="",
                reviews=[
                    dict(
                        judge="",
                        scores={k: [None, "", ""] for k in keys},
                        **(
                            {"first_read": "", "clip": ""}
                            if FIRST_READ.intersection(keys)
                            else {}
                        ),
                    )
                    for _ in range(2)
                ],
            )
            for case, keys in groups.items()
            for trial in TRIALS
        },
    )


def verify_file(folder, ref):
    require(
        isinstance(ref, dict) and set(ref) == {"path", "sha256"},
        "file reference required",
    )
    path = (folder / ref["path"]).resolve()
    require(
        path.is_relative_to(folder.resolve())
        and path.is_file()
        and path.stat().st_size > 0,
        f"missing artifact {path}",
    )
    require(digest(path) == ref["sha256"], f"stale evidence {path}")


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def check_first_read(folder, artifact, reviewer, *, cause=False):
    ref = reviewer["first_read"]
    verify_file(folder, ref)
    receipt = read(folder / ref["path"])
    require(receipt["judge"] == reviewer["judge"].strip(), "first read judge mismatch")
    entry = receipt["reads"][reviewer["clip"]]
    obs = entry["observation"]
    require(
        isinstance(obs, list)
        and len(obs) == (4 if cause else 3)
        and all(map(nonempty, obs)),
        "incomplete first read",
    )
    try:
        with zipfile.ZipFile(folder / artifact["path"]) as bundle:
            require(bundle.namelist().count("final.mp4") == 1, "one final.mp4 required")
            with bundle.open("final.mp4") as media:
                h = hashlib.sha256()
                for block in iter(lambda: media.read(1024 * 1024), b""):
                    h.update(block)
        require(h.hexdigest() == entry["sha256"], "first read media mismatch")
    except zipfile.BadZipFile as error:
        raise ValueError("invalid first read artifact") from error


def grade(folder, obj, blank):
    for key in ["suite", "source"]:
        require(obj[key] == blank[key], f"wrong {key} fingerprint")
    require(set(obj["runs"]) == set(blank["runs"]), "trial coverage differs")
    scores = {}
    issues = []
    gaps = []
    for run, expected in blank["runs"].items():
        r = obj["runs"][run]
        require(
            all(nonempty(r[x]) for x in ("model", "environment", "prompt", "seed")),
            run + " missing context",
        )
        for field in ["input", "artifact"]:
            verify_file(folder, r[field])
        judges = r["reviews"]
        require(
            len(judges) == 2
            and all(nonempty(j["judge"]) for j in judges)
            and judges[0]["judge"].strip() != judges[1]["judge"].strip(),
            run + " needs two independent ratings",
        )
        keys = set(expected["reviews"][0]["scores"])
        for j in judges:
            require(set(j["scores"]) == keys, run + " atom coverage differs")
            if FIRST_READ.intersection(keys):
                check_first_read(
                    folder, r["artifact"], j, cause="direction.cause" in keys
                )
        for k in sorted(keys):
            pair = []
            for j in judges:
                n, point, note = j["scores"][k]
                require(
                    type(n) is int
                    and 0 <= n <= 4
                    and nonempty(point)
                    and nonempty(note),
                    run + " " + k + " missing score, locator or observation",
                )
                pair.append(n)
            if abs(pair[0] - pair[1]) > 1:
                gaps.append([run, k, pair])
            scores[run, k] = min(pair)
            if min(pair) < 3:
                issues.append([run, k, pair])
    return scores, issues, gaps


def compare(folder, candidate, previous, current, prior, groups):
    now, issues, gaps = grade(folder, candidate, current)
    old, _, base_gaps = grade(folder, previous, prior)
    all_runs = list(candidate["runs"].values()) + list(previous["runs"].values())
    artifacts = {r["artifact"]["sha256"] for r in all_runs}
    inputs = {r["input"]["sha256"] for r in all_runs}
    require(len(artifacts) == len(all_runs), "execution bundle used more than once")
    require(not (inputs & artifacts), "input bundle used as output")
    losses, gains, votes = [], [], Counter()
    by_case = defaultdict(Counter)
    for run, r in candidate["runs"].items():
        b = previous["runs"][run]
        for key in ("model", "environment", "prompt", "seed"):
            require(r[key] == b[key], run + " unpaired " + key)
        require(r["input"]["sha256"] == b["input"]["sha256"], run + " different inputs")
        require(
            {j["judge"].strip() for j in r["reviews"]}
            == {j["judge"].strip() for j in b["reviews"]},
            run + " unpaired reviewers",
        )
        if run.split(".")[0] in CREATIVE:
            for judge in r["reviews"]:
                vote, point, note = judge["preference"]
                require(
                    vote in ("win", "tie", "loss")
                    and nonempty(point)
                    and nonempty(note),
                    run + " invalid preference",
                )
                votes[vote] += 1
                by_case[run.split(".")[0]][vote] += 1
    for case in groups:
        runs = [case + "." + t for t in TRIALS]
        require(
            len({candidate["runs"][r]["input"]["sha256"] for r in runs}) == 3,
            case + " needs distinct normal, boundary and held-out inputs",
        )
        for k in groups[case]:
            a, b = ([v[run, k] for run in runs] for v in (now, old))
            if any(x < y for x, y in zip(a, b)):
                losses.append([k, b, a])
            elif statistics.median(a) > statistics.median(b):
                gains.append([k, b, a])
    ok = not (
        issues
        or gaps
        or base_gaps
        or losses
        or any(v["loss"] > v["win"] for v in by_case.values())
    )
    return dict(
        ok=ok,
        failures=issues,
        disagreements=gaps + base_gaps,
        regressions=losses,
        improvements=gains,
        blind_votes=dict(votes),
        votes_by_case=dict(by_case),
        rated=len(now),
        scores={r + "/" + k: n for (r, k), n in now.items()},
    )


def evaluate(root, cases, atoms):
    actual = inventory(root)
    scope = read(HERE / "scope.json")
    drift = sorted(k for k in set(actual) | set(scope) if actual.get(k) != scope.get(k))
    tests = check(root)
    removed = []
    for name in ("baseline.json", "required.json"):
        floor = read(HERE / name)
        removed.extend(set(floor["auto"]) - set(tests))
        removed.extend(set(floor["review_ids"]) - set(atoms))
    removed = sorted(set(removed))
    counts = Counter(t["file"] for t in tests.values())
    human = Counter()
    mapped = defaultdict(set)
    for k, (line, *_) in atoms.items():
        path = FILES[k.split(".")[0]]
        human[path] += 1
        bounds = list(map(int, line.split("-")))
        mapped[path].update(range(bounds[0], bounds[-1] + 1))
        require(
            1
            <= bounds[0]
            <= bounds[-1]
            <= len((root / path).read_text(encoding="utf8").splitlines()),
            f"bad locator {k} {path}:{line}",
        )
    tested = {
        t["file"]
        for k, t in tests.items()
        if not k.startswith(("links.", "load.", "meta."))
    }
    unknown = sorted(set(actual) - tested - set(human))
    for path in sorted(set(FILES.values())):
        lines = (root / path).read_text(encoding="utf8").splitlines()
        for n, line in enumerate(lines, 1):
            if not line.strip() or line.startswith(("#", "---", "```")):
                continue
            if (path == ENTRY and n <= 4) or (path == UI and n == 1):
                continue
            if line.startswith("|") and (
                line.startswith("| ---")
                or n < len(lines)
                and lines[n].startswith("| ---")
            ):
                continue
            if n not in mapped[path]:
                unknown.append(f"{path}:{n}")
    coverage = {p: dict(auto=counts[p], review=human[p]) for p in actual}
    failed = [k for k, v in tests.items() if not v["ok"]]
    suite = fingerprint({k: digest(HERE / k) for k in SUITE})
    env = {
        "python": platform.python_version(),
        "node": subprocess.check_output(["node", "-v"], text=True).strip(),
    }
    for tool in ["ffmpeg", "ffprobe"]:
        env[tool] = subprocess.check_output([tool, "-version"], text=True).splitlines()[
            0
        ]
    return dict(
        source=fingerprint(actual),
        files=actual,
        suite=suite,
        environment=env,
        changed=drift,
        unmapped=unknown,
        coverage=coverage,
        auto=tests,
        failed=failed,
        cases=len(cases),
        atoms=len(atoms),
        review="NOT_RUN",
        removed=removed,
        auto_ok=not (failed or unknown or drift or removed),
        release=False,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["auto", "full", "scoped", "prepare", "hash"])
    p.add_argument("--target", type=Path, default=HERE.parent)
    p.add_argument("--case", help="one complete case, scoped mode only")
    p.add_argument("--base", type=Path, help="trusted reference checkout")
    p.add_argument("--evidence", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    require(
        (args.mode == "scoped") == (args.case is not None),
        "use --case only and always with scoped",
    )
    if args.mode == "hash":
        require(args.evidence and args.evidence.is_file(), "use --evidence FILE")
        print(digest(args.evidence))
        return 0
    cases, atoms, groups = catalog()
    root = args.target.resolve()
    if args.mode == "prepare":
        require(args.out and args.base, "prepare needs --out NEW_DIR --base DIR")
        dest = args.out.resolve()
        require(
            not dest.is_relative_to(root)
            and not dest.is_relative_to(args.base.resolve()),
            "put evidence outside both checkouts",
        )
        dest.mkdir(parents=True, exist_ok=False)
        suite = fingerprint({k: digest(HERE / k) for k in SUITE})
        for name, skill in [("base", args.base.resolve()), ("candidate", root)]:
            data = template(fingerprint(inventory(skill)), suite, groups)
            if name == "candidate":
                for run, r in data["runs"].items():
                    if run.split(".")[0] in CREATIVE:
                        for j in r["reviews"]:
                            j["preference"] = [None, "", ""]
            dump(dest / (name + ".json"), data)
        dump(dest / "briefs.json", {k: v[0] for k, v in cases.items()})
        print(dest)
        return 0
    report = evaluate(root, cases, atoms)
    if args.base:
        base = args.base.resolve()
        old = check(base)
        report["base_source"] = fingerprint(inventory(base))
        report["new_failures"] = [
            k for k in report["failed"] if k not in old or old[k]["ok"]
        ]
        report["fixed"] = [
            k
            for k, v in old.items()
            if not v["ok"] and report["auto"].get(k, {}).get("ok")
        ]
        report["missing_tests"] = sorted(set(old) - set(report["auto"]))
        report["auto_ok"] &= not report["missing_tests"]
    if args.mode in ("full", "scoped"):
        if args.mode == "scoped":
            require(args.case in groups, "unknown case")
            groups = {args.case: groups[args.case]}
            report.update(scope=args.case, scoped_ok=False)
        try:
            require(args.base and args.evidence, "need --base DIR --evidence DIR")
            d = args.evidence.resolve()
            current = template(report["source"], report["suite"], groups)
            require(
                report["base_source"] != report["source"],
                "same production files on both sides",
            )
            prior = template(report["base_source"], report["suite"], groups)

            def submission(name):
                doc = read(d / (name + ".json"))
                if args.mode == "scoped":
                    doc["runs"] = {
                        k: v
                        for k, v in doc["runs"].items()
                        if k.startswith(args.case + ".")
                    }
                return doc

            report["review"] = compare(
                d,
                submission("candidate"),
                submission("base"),
                current,
                prior,
                groups,
            )
            field = "release" if args.mode == "full" else "scoped_ok"
            report[field] = report["auto_ok"] and report["review"]["ok"]
        except (ValueError, KeyError, TypeError, OSError) as e:
            report["review"] = {"ok": False, "blocked": str(e)}
    if args.out:
        dump(args.out, report)
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in ("auto", "files", "environment", "review")
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(
        "review:",
        {k: v for k, v in report["review"].items() if k != "scores"}
        if isinstance(report["review"], dict)
        else report["review"],
    )
    status = {"scoped": "scoped_ok", "full": "release"}.get(args.mode, "auto_ok")
    return 0 if report[status] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as e:
        print("BLOCKED:", e, file=sys.stderr)
        raise SystemExit(2)
