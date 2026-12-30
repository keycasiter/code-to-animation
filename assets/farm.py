"""Offline shard protocol. Each worker uses a private directory and a frozen revision."""

import hashlib
from pathlib import Path
from math import isfinite
from PIL import Image


def partition(costs, workers):
    if (
        not costs
        or type(workers) is not int
        or workers < 1
        or workers > len(costs)
        or any(not isfinite(c) or c <= 0 for c in costs)
    ):
        raise ValueError("positive per-frame costs and worker count required")
    jobs = [[] for i in range(workers)]
    load = [0.0] * workers
    for f in sorted(range(len(costs)), key=lambda i: -costs[i]):
        i = min(range(workers), key=load.__getitem__)
        jobs[i].append(f)
        load[i] += costs[f]
    return [sorted(job) for job in jobs]


def _file(folder, i, size):
    if type(i) is not int or i < 0:
        raise ValueError("invalid frame")
    p = Path(folder) / f"{i:07d}.png"
    if p.is_symlink() or not p.is_file():
        raise ValueError(f"missing frame {i}")
    try:
        with Image.open(p) as im:
            if im.format != "PNG" or im.size != tuple(size) or im.n_frames != 1:
                raise ValueError("frame format")
            im.load()
    except OSError as e:
        raise ValueError(f"unreadable frame {i}") from e
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


def receipt(folder, revision, frames, size):
    if (
        not isinstance(revision, str)
        or not revision.strip()
        or not frames
        or len(set(frames)) != len(frames)
    ):
        raise ValueError("missing revision or repeated frames")
    return dict(
        revision=revision, frames=[[i, _file(folder, i, size)[1]] for i in frames]
    )


def collect(pairs, revision, count, size):
    """Return verified paths in display order without copying or deleting sources."""
    if (
        type(count) is not int
        or count < 1
        or not isinstance(revision, str)
        or not revision.strip()
    ):
        raise ValueError("need positive count and revision")
    out = {}
    for folder, record in pairs:
        if record.get("revision") != revision or not record.get("frames"):
            raise ValueError("stale or empty shard")
        for i, h in record["frames"]:
            if type(i) is not int or not 0 <= i < count or i in out:
                raise ValueError(f"bad or duplicate frame {i}")
            p, d = _file(folder, i, size)
            if h != d:
                raise ValueError(f"checksum mismatch at {i}")
            out[i] = p
    if len(out) != count:
        raise ValueError("missing frames")
    return [out[i] for i in range(count)]
