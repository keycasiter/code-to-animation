"""Optional Blender background test. Use factory startup in a separate process."""

import sys
from pathlib import Path
import math
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
from studio import lens, surface, softbox
from kinetics import rail, smooth

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir(parents=True, exist_ok=False)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 6
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 480, 320
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (
    0.04,
    0.05,
    0.075,
    1,
)
for obj in list(scene.objects):
    if obj.type != "CAMERA":
        obj.hide_render = True
cam = scene.camera
softbox(scene.collection, (-3, -4, 5), (0, 0, 0), 520, 4)
softbox(scene.collection, (2, 2, 3), (0, 0, 0), 450, 2, (0.56, 0.8, 1))
alloy = surface("alloy", (0.72, 0.25, 0.055), metallic=0.72, grain=0.25)
ceramic = surface("ceramic", (0.04, 0.16, 0.2), roughness=0.28)
for i in range(3):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=1 - i * 0.23,
        minor_radius=0.102,
        major_segments=96,
        minor_segments=24,
    )
    obj = bpy.context.object
    obj.data.materials.append(alloy if i == 1 else ceramic)
    bpy.ops.object.shade_smooth()
    obj.rotation_euler.x = 0.42 + i * 0.56
move = rail([(-3, -5, 2), (-2, -5.8, 1.8), (2, -5.8, 1.8), (3, -5, 2)])
for n in (0, 12, 24):
    eye = move(smooth(n / 24))
    d = lens(cam, eye, (0, 0, 0), 68, 5.6)
    assert math.isclose(d, math.dist(eye, (0, 0, 0)), rel_tol=1e-6)
    assert abs(cam.data.dof.focus_distance - d) < 1e-5
    scene.render.filepath = str(out / f"test-{n}.png")
    bpy.ops.render.render(write_still=True)
print("studio.camera / studio.surface / studio.lighting OK")

# Use the same local image in two roles, without changing the original image settings.
from studio import brushed, framing, strip, textured, turned

cam.data.sensor_fit = "HORIZONTAL"
cam.data.sensor_width = 36
lens(cam, (0, -5, 0), (0, 0, 0), 50)
bpy.context.view_layer.update()
marks = framing(
    scene, cam, {"centre": (0, 0, 0), "back": (0, -6, 0), "off": (25, 0, 0)}
)
assert (
    marks["centre"]["inside"]
    and not marks["back"]["inside"]
    and not marks["off"]["inside"]
)
assert abs(marks["centre"]["x"] - 0.5) < 0.001
light = strip(scene.collection, (1, 1, 3), (0, 0, 0), 100, 0.4, 3)
assert light.data.shape == "RECTANGLE" and light.data.size_y == 3
metal = brushed("test", (0.8, 0.35, 0.1))
ring = turned(
    scene.collection, "ring", [(0.7, 0), (1, 0), (1, 0.1), (0.7, 0.1)], metal, 64, 0.01
)
assert len(ring.data.polygons) == 256
source = out / "test-0.png"
mat = textured("UV", source, roughness=source, normal=source)
maps = {n.label: n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"}
assert maps["Base Color"].colorspace_settings.name == "sRGB"
assert (
    maps["Roughness"].colorspace_settings.name
    == maps["Normal"].colorspace_settings.name
    == "Non-Color"
)
assert any(
    n.type == "NORMAL_MAP" and n.outputs[0].is_linked for n in mat.node_tree.nodes
)
print(
    "studio.framing / studio.turned / studio.brushed / studio.strip / studio.textured OK"
)
