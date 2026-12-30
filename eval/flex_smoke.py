"""Independent Blender volume check on a simplified elbow model. Use factory startup."""

from pathlib import Path
import sys
import math
import json
import bpy
import bmesh

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import acting, studio, meshcheck  # noqa: E402


def run(out):
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("background factory startup only")
    out.mkdir(parents=True)
    scene = bpy.context.scene
    for ob in list(scene.objects):
        if ob != scene.camera:
            bpy.data.objects.remove(ob, do_unlink=True)
    volume = 0.00034
    start = (-0.28, 0, 0.045)
    a = (0, 0, 0)

    def pt(angle, r):
        v = math.radians(angle)
        return (math.cos(v) * r, 0, math.sin(v) * r)

    def mesh_at(angle):
        return acting.belly(start, pt(angle, 0.052), volume, segments=36, sides=32)

    records = []
    for angle in [5, 35, 65, 95, 115, 65, 5]:
        verts, faces = mesh_at(angle)
        geom = bpy.data.meshes.new("Test")
        geom.from_pydata(verts, [], faces)
        bm = bmesh.new()
        try:
            bm.from_mesh(geom)
            measured = bm.calc_volume(signed=True)
            assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
            assert abs(measured / volume - 1) < 1e-5, (angle, measured)
        finally:
            bm.free()
            bpy.data.meshes.remove(geom)
        records.append(
            dict(
                angle=angle,
                cubic_metres=measured,
                length=math.dist(start, verts[-1]),
                width=max(p[1] for p in verts) - min(p[1] for p in verts),
            )
        )
    assert (
        records[0] == records[-1]
        and records[2] == records[-2]
        and records[4]["width"] > records[0]["width"]
    )
    (out / "flex.json").write_text(json.dumps(records, indent=2))
    bone = studio.surface("Bone", (0.96, 0.81, 0.60))
    joint = studio.surface("Socket", (0.85, 0.39, 0.06), 0.25, 0.52)
    tissue = acting.skin("Tissue", (0.48, 0.054, 0.036), scale=0.003)

    def bar(root, tip):
        from mathutils import Vector

        u, v = Vector(root), Vector(tip)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=0.014, depth=(u - v).length, location=(u + v) / 2
        )
        ob = bpy.context.object
        ob.data.materials.append(bone)
        ob.rotation_euler = (v - u).to_track_quat("Z", "Y").to_euler()
        return ob

    def ball(p):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.023, location=p)
        ob = bpy.context.object
        ob.data.materials.append(joint)
        for poly in ob.data.polygons:
            poly.use_smooth = True
        return ob

    bar((-0.30, 0, 0), a)
    bar((-0.30, 0, 0), start)
    ball(a)
    ball((-0.30, 0, 0))
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 640
    scene.render.resolution_y = 400
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (
        0.008,
        0.025,
        0.045,
        1,
    )
    studio.softbox(scene.collection, (-0.32, -0.43, 0.58), a, 12, 0.53)
    studio.softbox(scene.collection, (0.3, 0.25, 0.3), a, 7, 0.4, (0.55, 0.7, 1))
    studio.lens(scene.camera, (-0.04, -1.14, 0.19), (-0.04, 0, 0.102), 62)
    for angle in [5, 65, 115]:
        verts, faces = mesh_at(angle)
        me = bpy.data.meshes.new("Belly")
        me.from_pydata(verts, [], faces)
        ob = bpy.data.objects.new("Flexor", me)
        scene.collection.objects.link(ob)
        me.materials.append(tissue)
        for poly in me.polygons:
            poly.use_smooth = True
        tip = pt(angle, 0.22)
        fore = bar(a, tip)
        hand = ball(tip)
        assert meshcheck.evaluated(ob)["boundary"] == 0
        scene.render.filepath = str(out / f"angle-{angle}.png")
        bpy.ops.render.render(write_still=True)
        for item in (fore, hand, ob):
            bpy.data.objects.remove(item, do_unlink=True)
    print("PASS", records[0], records[4])


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
