"""Factory-only Blender check of simulation, EXR and five surface recipes."""

import bpy
from pathlib import Path
import sys
import json

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import dynamics as dyn, finishing as fx, studio as st  # noqa: E402


def run():
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("use factory startup in a new process")
    out = Path(sys.argv[sys.argv.index("--") + 1])
    out.mkdir(parents=True)
    s = bpy.context.scene
    bpy.data.objects["Cube"].hide_render = True
    s.frame_start = 1
    s.frame_end = 480
    s.render.fps = 240
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -0.05))
    floor = bpy.context.object
    for v in floor.data.vertices:
        v.co.x *= 16
        v.co.y *= 12
        v.co.z *= 0.1
    floor.data.materials.append(st.surface("Ground", (0.022, 0.043, 0.069)))
    dyn.rigid(floor, fixed=True)
    balls = []
    for i, key in enumerate(["enamel", "ceramic", "brass", "glass", "felt"]):
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=0.38,
            location=((i - 2) * 0.92, 0, 1.6 + 0.35 * i),
            segments=48,
            ring_count=24,
        )
        item = bpy.context.object
        item.name = key
        item.data.materials.append(
            fx.material(
                key, ["#C8402F", "#FFF3CB", "#D99623", "#C0F5FA", "#2F7676"][i], key
            )
        )
        bpy.ops.object.shade_smooth()
        dyn.rigid(item, shape="SPHERE", bounce=0.42)
        item.rigid_body.linear_damping = 0
        balls.append(item)
    floor.rigid_body.restitution = 0.75
    s.rigidbody_world.substeps_per_frame = 10
    s.rigidbody_world.point_cache.frame_end = s.frame_end
    rows = dyn.bake_world(s, balls, 1, s.frame_end + 1)
    hits = {}
    for name, mats in rows.items():
        gaps = [m[2][3] - 0.38 for m in mats]
        hits[name] = dyn.crossings(gaps, 0.019, 0.048)
        expected = (2 * gaps[0] / abs(s.gravity.z)) ** 0.5
        assert hits[name] and abs(hits[name][0] / s.render.fps - expected) < 1 / 120, (
            name,
            expected,
            hits[name],
        )
        assert hits[name] and abs(gaps[-1]) < 0.022 and min(gaps) > -0.06, (
            name,
            min(gaps),
            gaps[-1],
        )
    (out / "rigid.json").write_text(
        json.dumps(dict(rows=rows, hits=hits, fps=s.render.fps))
    )
    s.render.engine = "CYCLES"
    s.cycles.samples = 10
    s.render.resolution_x, s.render.resolution_y = 820, 292
    s.render.resolution_percentage = 100
    st.lens(s.camera, (0, -7, 1.78), (0, 0, 0.4), 51)
    key_light = st.strip(s.collection, (-3, -2, 4), (0, 0, 0.4), 420, 1, 3)
    st.strip(s.collection, (3, 1.2, 2), (0, 0, 0.4), 340, 2, 1, (0.45, 0.68, 1))
    s.render.filepath = str(out / "surfaces.png")
    bpy.ops.render.render(write_still=True)
    for name, eye, power in [
        ("rim", (0, -7, 1.78), 84),
        ("left", (-3, -6.5, 2.6), 420),
        ("right", (3, -6.5, 2.6), 420),
    ]:
        key_light.data.energy = power
        st.lens(s.camera, eye, (0, 0, 0.4), 48 if name != "rim" else 51)
        bpy.context.view_layer.update()
        projected = st.framing(
            s, s.camera, {o.name: o.matrix_world.translation for o in balls}, 0.06
        )
        assert all(point["inside"] for point in projected.values())
        s.render.filepath = str(out / (name + ".png"))
        bpy.ops.render.render(write_still=True)
    st.lens(s.camera, (0, -7, 1.78), (0, 0, 0.4), 51)
    fx.layers(s, bpy.context.view_layer)
    s.render.filepath = str(out / "layers.exr")
    bpy.ops.render.render(write_still=True)
    print("PASS", hits)


if __name__ == "__main__":
    run()
