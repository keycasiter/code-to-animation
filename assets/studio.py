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
