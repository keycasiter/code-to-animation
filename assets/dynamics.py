"""Optional Blender rigid proxies. Bake forward once before nonsequential rendering."""

from math import isfinite


def rigid(obj, *, shape="BOX", mass=1.0, fixed=False, bounce=0.2, friction=0.5):
    if (
        shape not in {"BOX", "SPHERE", "CONVEX_HULL", "CAPSULE"}
        or not isfinite(mass)
        or mass <= 0
        or not 0 <= bounce <= 1
        or not 0 <= friction <= 1
    ):
        raise ValueError("invalid rigid controls")
    import bpy

    if (
        obj.type != "MESH"
        or obj.rigid_body
        or obj.parent
        or any(abs(s - 1) > 1e-6 for s in obj.scale)
    ):
        raise ValueError("use a new unparented mesh proxy with scale applied")
    with bpy.context.temp_override(
        active_object=obj,
        object=obj,
        selected_objects=[obj],
        selected_editable_objects=[obj],
    ):
        if "FINISHED" not in bpy.ops.rigidbody.object_add():
            raise ValueError("cannot attach rigid body")
    rb = obj.rigid_body
    rb.type = "PASSIVE" if fixed else "ACTIVE"
    rb.collision_shape = shape
    rb.mass = mass
    rb.restitution = bounce
    rb.friction = friction
    return rb


def bake_world(scene, objects, start, stop):
    """Object world matrices, row-major. Run from the simulation start, include pre-roll."""
    import bpy

    if (
        scene != bpy.context.scene
        or type(start) is not int
        or type(stop) is not int
        or not start < stop
        or not objects
        or len(set(o.name for o in objects)) != len(objects)
    ):
        raise ValueError("active scene, nonempty interval and unique proxies required")
    world = scene.rigidbody_world
    if (
        not world
        or world.point_cache.frame_start != start
        or world.point_cache.frame_end < stop - 1
    ):
        raise ValueError("match the simulation cache start and range")
    rows = {o.name: [] for o in objects}
    for i in range(start, stop):
        scene.frame_set(i)
        deps = bpy.context.evaluated_depsgraph_get()
        for o in objects:
            matrix = o.evaluated_get(deps).matrix_world
            rows[o.name].append([list(v) for v in matrix])
    return rows


def crossings(samples, enter, leave):
    """Hysteresis for signed contact gaps. Initial contact has no onset."""
    if (
        not samples
        or not all(map(isfinite, (enter, leave, *samples)))
        or not enter < leave
    ):
        raise ValueError("need ordered thresholds and finite distances")
    contact = samples[0] <= enter
    hits = []
    for i, value in enumerate(samples[1:], 1):
        if not contact and value <= enter:
            hits.append(i)
            contact = True
        elif value >= leave:
            contact = False
    return hits


def rest_map(track, anchor, target, scale):
    """Translate and uniformly scale world landmark displacements in aligned coordinates."""
    if not track or not isfinite(scale) or scale <= 0:
        raise ValueError("positive skeleton scale required")
    if any(len(v) != 3 or not all(map(isfinite, v)) for v in [anchor, target, *track]):
        raise ValueError("finite XYZ landmarks required")
    return [
        tuple(b + (x - a) * scale for a, b, x in zip(anchor, target, p)) for p in track
    ]
