"""Local dependency records and GLB 2.0 metadata. Provenance is supplied by the owner."""

import hashlib
import json
from pathlib import Path
import struct


def _item(root, name):
    root = Path(root).resolve()
    p = (root / name).resolve()
    if Path(name).is_absolute() or not p.is_relative_to(root) or not p.is_file():
        raise ValueError(f"missing or external asset: {name}")
    return p


def _sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def inventory(root, entries):
    """entries contain (relative path, source, permitted use), no automatic license inference."""
    result = {}
    for name, source, usage in entries:
        p = _item(root, name)
        key = p.relative_to(Path(root).resolve()).as_posix()
        if key in result or not source.strip() or not usage.strip():
            raise ValueError(f"duplicate entry or missing source/use: {name}")
        result[key] = dict(source=source, usage=usage, sha256=_sha(p))
    if not result:
        raise ValueError("empty inventory")
    return result


def verify(root, manifest):
    changed = []
    for name, row in manifest.items():
        try:
            if _sha(_item(root, name)) == row["sha256"]:
                continue
        except ValueError:
            pass
        changed.append(name)
    return changed


def glb(path):
    """Inspect declared GLB structure without importing a scene or fetching dependencies."""
    path = Path(path)
    with path.open("rb") as f:
        header = f.read(20)
        if len(header) != 20:
            raise ValueError("truncated GLB")
        magic, v, length, n, kind = struct.unpack("<4sIII4s", header)
        if (
            (magic, v, kind) != (b"glTF", 2, b"JSON")
            or length != path.stat().st_size
            or n > length - 20
            or n % 4
        ):
            raise ValueError("expected GLB 2.0 with a valid JSON chunk")
        doc = json.loads(f.read(n))
    nodes = doc.get("nodes", [])
    if doc.get("asset", {}).get("version") != "2.0" or not nodes:
        raise ValueError("missing GLB nodes or version")

    def node(i):
        if type(i) is not int or not 0 <= i < len(nodes):
            raise ValueError("invalid node index")
        return nodes[i].get("name", f"node-{i}")

    return dict(
        nodes=[
            dict(name=node(i), children=[node(j) for j in o.get("children", [])])
            for i, o in enumerate(nodes)
        ],
        skins=[[node(i) for i in s["joints"]] for s in doc.get("skins", [])],
        animations=[
            a.get("name", f"clip-{i}") for i, a in enumerate(doc.get("animations", []))
        ],
        materials=[
            a.get("name", f"mat-{i}") for i, a in enumerate(doc.get("materials", []))
        ],
        morphs=[
            dict(
                names=m.get("extras", {}).get("targetNames", []),
                count=max(
                    (len(p.get("targets", [])) for p in m.get("primitives", [])),
                    default=0,
                ),
            )
            for m in doc.get("meshes", [])
        ],
        external=[
            r["uri"]
            for k in ("images", "buffers")
            for r in doc.get(k, [])
            if r.get("uri") and not r["uri"].startswith("data:")
        ],
    )


def rig(armature, bones, face=None, channels=()):
    """Validate explicit mapping on a Blender scene copy. No automatic retargeting."""
    if (
        armature.type != "ARMATURE"
        or not bones
        or len(set(bones.values())) != len(bones)
    ):
        raise ValueError("expected rig and unique bone mapping")
    missing = set(bones.values()) - set(armature.pose.bones.keys())
    keys = getattr(getattr(face, "data", None), "shape_keys", None)
    available = (
        set(keys.key_blocks.keys()) - {keys.reference_key.name}
        if keys and keys.use_relative
        else set()
    )
    if missing or set(channels) - available:
        raise ValueError(
            f"missing bones {sorted(missing)} or expressions {sorted(set(channels) - available)}"
        )
    return {role: armature.pose.bones[name] for role, name in bones.items()}


def bind_face_take(mesh, name):
    """Activate one named, unretimed NLA take on an imported Blender 5 copy only."""
    keys = getattr(mesh.data, "shape_keys", None)
    anim = keys.animation_data if keys else None
    if not name or not anim or anim.action or anim.drivers:
        raise ValueError("expected inactive, undriven facial tracks on a copy")
    candidates = [
        s
        for track in anim.nla_tracks
        for s in track.strips
        if s.type == "CLIP" and s.action and s.action.name == name
    ]
    if len(candidates) != 1:
        raise ValueError(f"expected one facial take: {name}")
    strip = candidates[0]
    if (
        not strip.action_slot
        or strip.scale != 1
        or strip.repeat != 1
        or strip.use_reverse
        or strip.use_animated_time
        or abs(strip.frame_start - strip.action_frame_start) > 1e-4
        or abs(strip.frame_end - strip.action_frame_end) > 1e-4
    ):
        raise ValueError("preserve retimed strips in the existing NLA editor")
    anim.action = strip.action
    anim.action_slot = strip.action_slot
    anim.use_nla = False
