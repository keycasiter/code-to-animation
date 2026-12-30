"""Isolated Blender smoke test. Run with factory startup in a separate background process."""

import bpy
import tempfile
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import inventory, performance as act  # noqa: E402


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("expected rejection")


def run():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Run in a new background process with --factory-startup")
    ctx = bpy.context
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = ctx.object
    root = arm.data.edit_bones[0]
    root.name = "Spine"
    top = arm.data.edit_bones.new("Head")
    top.parent = root
    top.use_connect = True
    top.tail = (0, 0, 2)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1))
    mesh = ctx.object
    mesh.name = "Mask"
    for name, sign in [("Head", 1), ("Spine", -1)]:
        mesh.vertex_groups.new(name=name).add(
            [v.index for v in mesh.data.vertices if v.co.z * sign > 0], 1, "REPLACE"
        )
    mesh.modifiers.new("Skin", "ARMATURE").object = arm
    mesh.parent = arm
    mesh.shape_key_add(name="Basis")
    blink = mesh.shape_key_add(name="Blink")
    for v in blink.data:
        if v.co.z > 0:
            v.co.z -= 0.23
    for frame, value in [(1, 0), (12, 0.44)]:
        pose = arm.pose.bones["Head"]
        pose.rotation_mode = "XYZ"
        pose.rotation_euler.z = value
        pose.keyframe_insert(data_path="rotation_euler", frame=frame)
        act.face(mesh, {"Blink": [(1, 0), (12, 1)]}, frame)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in (mesh, arm):
        obj.select_set(True)
    ctx.scene.frame_end = 12
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "mask.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            use_selection=True,
            export_format="GLB",
            export_animations=True,
            export_animation_mode="SCENE",
            export_frame_range=True,
        )
        info = inventory.glb(path)
        assert (
            info["skins"]
            and info["animations"]
            and any("Blink" in m["names"] and m["count"] for m in info["morphs"])
        ), info
        for o in list(ctx.scene.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.ops.import_scene.gltf(filepath=str(path))
    arm = next(o for o in ctx.scene.objects if o.type == "ARMATURE")
    mesh = next(o for o in ctx.scene.objects if o.type == "MESH")
    mapping = {"neck": "Spine", "head": "Head"}
    bones = inventory.rig(arm, mapping, mesh, ["Blink"])
    reject(lambda: inventory.rig(arm, {"head": "Absent"}))
    reject(lambda: act.face(mesh, {"Smile": [(3, 0.5)]}, 3))
    assert mesh.find_armature() == arm and mesh.vertex_groups.get("Head")
    # Blender may import the facial take as a separate, muted NLA track.
    facial = mesh.data.shape_keys.animation_data
    if not facial.action:
        reject(lambda: inventory.bind_face_take(mesh, "Missing"))
        inventory.bind_face_take(mesh, "Mask")
    reject(lambda: inventory.bind_face_take(mesh, "Mask"))

    def sample(f):
        ctx.scene.frame_set(f)
        dg = ctx.evaluated_depsgraph_get()
        obj = mesh.evaluated_get(dg)
        verts = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
        return (
            tuple(bones["head"].tail),
            verts,
            mesh.data.shape_keys.key_blocks["Blink"].value,
        )

    a, b, c = map(sample, [12, 1, 12])
    print("samples", a[0], b[0], a[2], b[2])
    assert a == c and a[0] != b[0] and a[1] != b[1] and abs(a[2] - b[2]) > 0.8
    bpy.ops.object.camera_add(location=(0, -6, 1))
    cam = ctx.object

    def visible():
        return act.first_surface(
            ctx.scene, ctx.evaluated_depsgraph_get(), cam, (0, 0, 1)
        )

    assert visible() == mesh.name
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -3, 1))
    assert visible() == ctx.object.name
    print("PASS GLB skin, bones, morph, animation, seeking, occlusion")


if __name__ == "__main__":
    run()
