"""World-space posing, acting curves and contact checks. Angles are in radians."""

from math import atan2, dist, hypot, isfinite, sqrt


def _v(v):
    if len(v) != 3 or not all(map(isfinite, v)):
        raise ValueError("expected a finite 3D point")
    return tuple(v)


def ik(root, target, pole, upper, lower):
    """Two rigid links. Return elbow, nearest attainable wrist, reachable flag."""
    a, b, c = map(_v, (root, target, pole))
    length = dist(a, b)
    if min(upper, lower, length) <= 1e-9 or not isfinite(upper + lower + length):
        raise ValueError("positive lengths and distinct root and target required")
    axis = [(y - x) / length for x, y in zip(a, b)]
    radial = [y - x for x, y in zip(a, c)]
    along = sum(x * y for x, y in zip(radial, axis))
    bend = [x - along * y for x, y in zip(radial, axis)]
    size = hypot(*bend)
    if size < 1e-8:
        raise ValueError("move pole away from the aim axis")
    span = min(max(length, abs(upper - lower)), upper + lower)
    foot = (upper**2 - lower**2 + span**2) / (2 * span)
    radius = sqrt(max(0, upper**2 - foot**2))
    elbow = tuple(x + foot * y + radius * z / size for x, y, z in zip(a, axis, bend))
    wrist = tuple(x + span * y for x, y in zip(a, axis))
    return elbow, wrist, span == length


def drift(points, start, end, tolerance):
    """Compare a planted world landmark to the start of its support, not the previous frame."""
    if not (0 <= start < end <= len(points) and isfinite(tolerance) and tolerance >= 0):
        raise ValueError("invalid support interval or tolerance")
    anchor = _v(points[start])
    return [i for i in range(start, end) if dist(anchor, _v(points[i])) > tolerance]


def gaze(origin, target, yaw_limit, pitch_limit):
    """Local forward -Y, up Z. Returns yaw (+right) and pitch (+up)."""
    x, y, z = (b - a for a, b in zip(_v(origin), _v(target)))
    if (
        not hypot(x, y, z)
        or min(yaw_limit, pitch_limit) < 0
        or not isfinite(yaw_limit + pitch_limit)
    ):
        raise ValueError(
            "distinct gaze target and finite nonnegative angular limits required"
        )
    return (
        max(-yaw_limit, min(yaw_limit, atan2(x, -y) if x or y else 0)),
        max(-pitch_limit, min(pitch_limit, atan2(z, hypot(x, y)))),
    )


def weights(curves, t, *, available=None):
    """Sparse shape-key tracks in a shared time unit. Clamped endpoints, smooth transitions."""
    if not isfinite(t) or not curves:
        raise ValueError("supply curves and a finite time")
    result = {}
    for name, keys in curves.items():
        if not keys or (available is not None and name not in available):
            raise ValueError(f"empty or unbound channel: {name}")
        if any(not isfinite(a) or not 0 <= v <= 1 for a, v in keys) or any(
            a >= b for (a, _), (b, _) in zip(keys, keys[1:])
        ):
            raise ValueError(f"invalid keys: {name}")
        value = keys[-1][1]
        for (a, u), (b, v) in zip(keys, keys[1:]):
            if t <= b:
                x = max(0, (t - a) / (b - a))
                value = u + (v - u) * x * x * (3 - 2 * x)
                break
        result[name] = value
    return result


def face(obj, curves, frame):
    """Key only named existing relative Blender shape keys. Validate before editing."""
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative:
        raise ValueError("relative shape keys required")
    blocks = keys.key_blocks
    values = weights(
        curves, frame, available=[b.name for b in blocks if b != keys.reference_key]
    )
    for name, value in values.items():
        block = blocks[name]
        if block.mute or not block.slider_min <= value <= block.slider_max:
            raise ValueError(f"disabled or limited channel: {name}")
    for name, value in values.items():
        blocks[name].value = value
        blocks[name].keyframe_insert(data_path="value", frame=frame)
    return values


def first_surface(scene, depsgraph, camera, point):
    """First viewport mesh along a perspective sightline, or None. Check framing separately."""
    from mathutils import Vector

    if camera.type != "CAMERA" or camera.data.type != "PERSP":
        raise ValueError("expected perspective camera")
    origin = camera.matrix_world.translation
    delta = Vector(_v(point)) - origin
    if delta.length <= 1e-8:
        raise ValueError("sightline has zero length")
    hit, _, _, _, obj, _ = scene.ray_cast(
        depsgraph, origin, delta.normalized(), distance=delta.length + 1e-5
    )
    return obj.name if hit else None
