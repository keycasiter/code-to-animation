"""Run in a disposable Blender process, factory startup."""

import bpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import acting, meshcheck  # noqa: E402

if not bpy.app.background or bpy.data.filepath:
    raise ValueError("factory background only")
ob = bpy.context.object
ob.data.materials.append(acting.skin("Skin", (0.45, 0.2, 0.12)))
raw = meshcheck.evaluated(ob, 1024)
assert (
    raw["triangles"] == 12
    and raw["boundary"] == raw["orientation"] == raw["nonmanifold"] == 0
    and not raw["degenerate"]
    and raw["texels_per_unit"] > 0
)
ob.scale = (2, 2, 2)
scaled = meshcheck.evaluated(ob)
assert abs(raw["texels_per_unit"] - 2 * scaled["texels_per_unit"]) < 1e-5
ob.modifiers.new("Smooth", "SUBSURF").levels = 2
smooth = meshcheck.evaluated(ob)
assert smooth["triangles"] > 12 and not smooth["collapsed_uv"]
print("PASS", raw, scaled, smooth)
