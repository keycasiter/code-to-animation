"""Shot-level dependency keys and resumable PNG frames. Use a dedicated local cache."""

import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import zlib
from .inventory import _sha, _item
from .production import timeline


def _signature(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def _png(path, size):
    """Structural checks and chunk CRCs without Pillow (Blender embedded Python)."""
    with path.open("rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("expected PNG")
        first = True
        data = False
        while True:
            head = f.read(8)
            if len(head) != 8:
                raise ValueError("truncated chunk header")
            n, kind = struct.unpack(">I4s", head)
            if n > path.stat().st_size - f.tell() - 4:
                raise ValueError("truncated PNG")
            raw = f.read(n)
            if f.read(4) != struct.pack(">I", zlib.crc32(raw, zlib.crc32(kind))):
                raise ValueError("PNG CRC")
            if first and (
                kind != b"IHDR"
                or n != 13
                or struct.unpack(">II", raw[:8]) != tuple(size)
            ):
                raise ValueError("wrong PNG dimensions")
            first = False
            data |= kind == b"IDAT" and n > 0
            if kind == b"IEND":
                if not data or n or f.read(1):
                    raise ValueError("incomplete PNG")
                return


class Reel:
    """A draw callback receives global frame, shot dict and a temporary PNG path."""

    def __init__(self, root, config, cache):
        self.root = Path(root).resolve()
        self.cache = Path(cache).resolve()
        self.config = json.loads(json.dumps(config, allow_nan=False))
        cfg = self.config
        if (
            not isinstance(cfg, dict)
            or not isinstance(cfg.get("shots"), list)
            or not isinstance(cfg.get("events", {}), dict)
            or not isinstance(cfg.get("inputs", []), list)
            or not isinstance(cfg.get("size"), list)
            or not {"revision", "fps"} <= cfg.keys()
        ):
            raise ValueError("invalid project fields")
        self.shots = cfg["shots"]
        self.size = cfg["size"]
        if (
            not self.shots
            or not isinstance(cfg["revision"], str)
            or not cfg["revision"].strip()
            or len(self.size) != 2
            or any(type(x) is not int or x < 1 for x in self.size)
        ):
            raise ValueError("need shots, renderer revision and size")
        self.spans = []
        end = 0
        for row in self.shots:
            if not isinstance(row, dict) or not {"id", "frames"} <= row.keys():
                raise ValueError("missing shot id or frames")
            n = row["frames"]
            if (
                not isinstance(row["id"], str)
                or type(n) is not int
                or not isinstance(row.get("inputs", []), list)
            ):
                raise ValueError("invalid shot")
            self.spans.append((row["id"], end, end + n))
            end += n
        self.events = timeline(
            self.spans,
            cfg.get("events", {}).items(),
            end,
            cfg["fps"],
            cfg.get("rate", 48000),
        )
        self.files = {}
        self.keys = {}
        shared = {k: v for k, v in cfg.items() if k != "shots"}
        self.frames = []
        for row, (name, start, end) in zip(self.shots, self.spans):
            paths = cfg.get("inputs", []) + row.get("inputs", [])
            for p in paths:
                if not isinstance(p, str) or not p.strip():
                    raise ValueError("need project-relative file names")
                if p not in self.files:
                    self.files[p] = _sha(_item(self.root, p))
            key = _signature([shared, start, row, {p: self.files[p] for p in paths}])
            self.keys[name] = key
            folder = self.cache / key
            if folder.is_symlink():
                raise ValueError("cache key must be a directory")
            for f in range(start, end):
                self.frames.append((row, folder / f"{f:07d}.png"))
        self._snapshot = _signature(cfg)

    def _check(self):
        if _signature(self.config) != self._snapshot or any(
            _sha(_item(self.root, p)) != h for p, h in self.files.items()
        ):
            raise ValueError("inputs changed, rebuild the plan")

    def pending(self):
        self._check()
        missing = []
        for f, (_, p) in enumerate(self.frames):
            stamp = p.with_suffix(".sha256")
            if p.parent.is_symlink() or p.is_symlink() or stamp.is_symlink():
                raise ValueError("unsafe cache link")
            if not (
                p.is_file()
                and stamp.is_file()
                and stamp.read_bytes() == _sha(p).encode()
            ):
                missing.append(f)
        return missing

    def preflight(self, project, extents, margin=0.02):
        """Check projected landmarks before rendering. Extents are normalized half-sizes."""
        from math import isfinite

        if (
            not extents
            or not 0 <= margin < 0.5
            or any(not (0 <= dx < 0.5 and 0 <= dy < 0.5) for dx, dy in extents.values())
        ):
            raise ValueError("need normalized landmark bounds and margin")
        self._check()
        closest = None
        for i, (row, _) in enumerate(self.frames):
            points = project(i, row)
            for key, (dx, dy) in extents.items():
                point = points.get(key) if isinstance(points, dict) else None
                tag = f"{row['id']} frame {i} landmark {key}"
                if not isinstance(point, dict) or not point.get("inside"):
                    raise ValueError(f"{tag}: missing or outside camera")
                x, y = point.get("x"), point.get("y")
                if not all(isinstance(v, (int, float)) and isfinite(v) for v in (x, y)):
                    raise ValueError(f"{tag}: invalid projection")
                gap = min(x - dx, 1 - x - dx, y - dy, 1 - y - dy)
                if gap < margin:
                    raise ValueError(f"{tag}: margin {gap:.6f} below {margin}")
                if closest is None or gap < closest["gap"]:
                    closest = dict(frame=i, shot=row["id"], landmark=key, gap=gap)
        self._check()
        return dict(frames=len(self.frames), closest=closest)

    def render(self, draw, limit=None):
        if limit is not None and (type(limit) is not int or limit < 0):
            raise ValueError("invalid frame limit")
        queue = self.pending()[:limit]
        for i in queue:
            row, p = self.frames[i]
            p.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=p.parent) as tmp:
                frame = Path(tmp) / p.name
                draw(i, row, frame)
                if frame.is_symlink() or not frame.is_file():
                    raise ValueError(f"missing frame {i}")
                _png(frame, self.size)
                stamp = frame.with_suffix(".sha256")
                stamp.write_text(_sha(frame))
                frame.replace(p)
                stamp.replace(p.with_suffix(".sha256"))
        self._check()
        return queue

    def paths(self):
        missing = self.pending()
        if missing:
            raise ValueError(
                f"incomplete render {len(missing)} pending from {missing[0]}"
            )
        return [p for _, p in self.frames]
