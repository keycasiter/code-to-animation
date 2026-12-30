"""Check cut plans, build sidechain gain curves and summarize paired observations."""


def continuity(shots, causes):
    """Each row: start,stop,beat,actor,target,side (-1/1, neutral=0 for reestablishing)."""
    end = 0
    order = {}
    sides = {}
    flags = []
    for a, b, key, who, what, side in shots:
        if (
            type(a) is not int
            or type(b) is not int
            or a != end
            or b <= a
            or key in order
            or not all(isinstance(v, str) and v.strip() for v in (key, who, what))
            or who == what
            or type(side) is not int
            or side not in (-1, 0, 1)
        ):
            raise ValueError(f"invalid shot at {a}")
        pair = frozenset((who, what))
        if side * sides.get(pair, 0) < 0:
            flags.append(a)
        sides[pair] = side
        order[key] = a
        end = b
    if not order:
        raise ValueError("empty sequence")
    for a, b in causes:
        if a not in order or b not in order or order[a] >= order[b]:
            raise ValueError(f"misordered cause {a} -> {b}")
    return flags


def duck(count, windows, attack, release, floor):
    """Linear gain envelope. Use samples or frames consistently; overlaps use the quieter gain."""
    if (
        type(count) is not int
        or count <= 0
        or any(type(v) is not int or v < 0 for v in [attack, release])
        or not 0 <= floor <= 1
    ):
        raise ValueError("invalid gain controls")
    out = [1.0] * count
    for a, b in windows:
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= count:
            raise ValueError("invalid speech window")
        for i in range(max(0, a - attack), min(count, b + release)):
            t = (a - i) / attack if i < a else (i - b) / release if i >= b else 0
            out[i] = min(out[i], floor + (1 - floor) * t)
    return out


def study(observations, conditions):
    """Binary task outcomes for paired participants. No inference about the population."""
    if (
        len(conditions) != 2
        or len(set(conditions)) != 2
        or not all(isinstance(c, str) and c.strip() for c in conditions)
    ):
        raise ValueError("two different conditions required")
    groups = {}
    for person, condition, correct in observations:
        if (
            not isinstance(person, str)
            or not person.strip()
            or condition not in conditions
            or type(correct) is not int
            or correct not in (0, 1)
        ):
            raise ValueError("need anonymous id, condition and 0/1")
        g = groups.setdefault(person.strip(), {})
        if condition in g:
            raise ValueError("duplicate response")
        g[condition] = correct
    if any(len(g) != 2 for g in groups.values()):
        raise ValueError("missing paired response")
    a, b = conditions
    diffs = [g[b] - g[a] for g in groups.values()]
    return dict(
        status="PAIRED" if groups else "NOT_RUN",
        pairs=len(groups),
        gains=diffs.count(1),
        losses=diffs.count(-1),
        ties=diffs.count(0),
    )
