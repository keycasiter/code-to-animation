"""Optional Blender helpers. Call inside Blender on a working copy of the scene."""


def surface(name, linear_rgb, roughness=0.32, metallic=0, grain=0, scale=35):
    if (
        len(linear_rgb) != 3
        or not all(0 <= v <= 1 for v in (*linear_rgb, roughness, metallic, grain))
        or not scale > 0
    ):
        raise ValueError("expected linear RGB and bounded surface controls")
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    for key, value in [
        ("Base Color", (*linear_rgb, 1)),
        ("Metallic", metallic),
        ("Roughness", roughness),
    ]:
        bsdf.inputs[key].default_value = value
    if grain:
        coords = nodes.new("ShaderNodeTexCoord")
        tex = nodes.new("ShaderNodeTexNoise")
        bump = nodes.new("ShaderNodeBump")
        tex.inputs["Scale"].default_value = scale
        bump.inputs["Strength"].default_value = grain
        links.new(coords.outputs["Object"], tex.inputs["Vector"])
        links.new(tex.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def aim(obj, eye, subject):
    from mathutils import Vector

    direction = Vector(subject) - Vector(eye)
    if obj.parent or direction.length < 1e-7:
        raise ValueError("use an unparented rig and distinct eye and target")
    obj.location = eye
    q = direction.to_track_quat("-Z", "Y")
    q.make_compatible(obj.rotation_quaternion)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = q
    return direction.length


def lens(camera, eye, subject, focal_mm=50, f_stop=None):
    if camera.type != "CAMERA" or focal_mm <= 0 or (f_stop is not None and f_stop <= 0):
        raise ValueError("invalid camera or optics")
    d = aim(camera, eye, subject)
    camera.data.lens = focal_mm
    dof = camera.data.dof
    dof.use_dof = f_stop is not None
    if f_stop is not None:
        dof.focus_object = None
        dof.focus_distance = d
        dof.aperture_fstop = f_stop
    return d


def softbox(collection, eye, subject, power, size, rgb=(1, 1, 1)):
    if power < 0 or size <= 0:
        raise ValueError("invalid area light")
    import bpy

    light = bpy.data.lights.new("Area", "AREA")
    light.energy, light.size, light.color = power, size, rgb
    obj = bpy.data.objects.new("Area", light)
    collection.objects.link(obj)
    aim(obj, eye, subject)
    return obj


def strip(collection, eye, subject, power, width, height, rgb=(1, 1, 1)):
    """A rectangular source for long reflections on curved surfaces."""
    if height <= 0:
        raise ValueError("positive strip height required")
    obj = softbox(collection, eye, subject, power, width, rgb)
    obj.data.shape = "RECTANGLE"
    obj.data.size_y = height
    return obj


def brushed(name, linear_rgb, roughness=0.34, stretch=(2, 2, 170), depth=0.00035):
    """Local-space stretched noise drives both micro-normal and roughness."""
    from math import isfinite

    if not (
        len(stretch) == 3 and all(isfinite(v) and v > 0 for v in (*stretch, depth))
    ):
        raise ValueError(
            "three positive texture scales and a positive bump distance required"
        )
    mat = surface(name, linear_rgb, roughness, metallic=1, grain=0.42, scale=1)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    by_type = {n.type: n for n in nodes}
    mapping = nodes.new("ShaderNodeVectorMath")
    mapping.operation = "MULTIPLY"
    mapping.inputs[1].default_value = stretch
    links.new(by_type["TEX_COORD"].outputs["Object"], mapping.inputs[0])
    noise = by_type["TEX_NOISE"]
    links.new(mapping.outputs[0], noise.inputs["Vector"])
    by_type["BUMP"].inputs["Distance"].default_value = depth
    remap = nodes.new("ShaderNodeMapRange")
    remap.inputs["To Min"].default_value = max(0, roughness - 0.14)
    remap.inputs["To Max"].default_value = min(1, roughness + 0.14)
    links.new(noise.outputs["Fac"], remap.inputs["Value"])
    links.new(remap.outputs["Result"], by_type["BSDF_PRINCIPLED"].inputs["Roughness"])
    return mat


def framing(scene, camera, landmarks, margin=0):
    """Project world landmarks after scene update. Frame inclusion does not test occlusion."""
    if not 0 <= margin < 0.5 or not landmarks or camera.data.type != "PERSP":
        raise ValueError(
            "perspective camera, landmarks and a margin in [0,.5) required"
        )
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    result = {}
    for name, xyz in landmarks.items():
        x, y, z = world_to_camera_view(scene, camera, Vector(xyz))
        inside = (
            camera.data.clip_start <= z <= camera.data.clip_end
            and margin <= x <= 1 - margin
            and margin <= y <= 1 - margin
        )
        result[name] = dict(x=x, y=y, depth=z, inside=inside)
    return result


def turned(collection, name, profile, material, segments=96, bevel=0):
    """A local-Z ring. Keep the bevel narrower than the smallest feature."""
    if bevel < 0:
        raise ValueError("nonnegative bevel required")
    if __package__:
        from .shot import revolve
    else:
        from shot import revolve
    vertices, faces = revolve(profile, segments)
    import bpy

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if bevel:
        mod = obj.modifiers.new("Edge break", "BEVEL")
        mod.width, mod.segments, mod.harden_normals = bevel, 3, True
        obj.modifiers.new("Shading", "WEIGHTED_NORMAL")
    return obj


def textured(name, color, *, roughness=None, metallic=None, normal=None):
    """Build a new UV material from separate local maps. OpenGL tangent normals only."""
    from pathlib import Path

    maps = {
        "Base Color": color,
        "Roughness": roughness,
        "Metallic": metallic,
        "Normal": normal,
    }
    if color is None or any(
        not Path(path).is_file() for path in maps.values() if path is not None
    ):
        raise ValueError("provide local color and optional scalar or tangent maps")
    import bpy

    mat = surface(name, (1, 1, 1))
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    uv = nodes.new("ShaderNodeTexCoord")
    for slot, path in maps.items():
        if path is None:
            continue
        tex = nodes.new("ShaderNodeTexImage")
        tex.label = slot
        # Color space belongs to the image datablock. Never re-tag the user's image.
        tex.image = bpy.data.images.load(
            str(Path(path).resolve()), check_existing=False
        )
        tex.image.colorspace_settings.name = (
            "sRGB" if slot == "Base Color" else "Non-Color"
        )
        links.new(uv.outputs["UV"], tex.inputs["Vector"])
        source = tex.outputs["Color"]
        if slot == "Normal":
            decoder = nodes.new("ShaderNodeNormalMap")
            links.new(source, decoder.inputs["Color"])
            source = decoder.outputs["Normal"]
        links.new(source, shader.inputs[slot])
    return mat
