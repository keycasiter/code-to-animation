"""Blender 5.1 background-only, scene-linear EXR pass correction on trusted local files."""

from pathlib import Path
import argparse
import math
import sys
import struct


def factor(stops):
    if not math.isfinite(stops) or abs(stops) > 12:
        raise ValueError("exposure out of bounds")
    return 2.0**stops


def dimensions(src):
    def key(f):
        b = bytearray()
        while len(b) <= 255:
            c = f.read(1)
            if c == b"\x00":
                return bytes(b)
            if not c:
                break
            b.extend(c)
        raise ValueError("bad EXR key")

    with src.open("rb") as f:
        if f.read(4) != b"\x76\x2f\x31\x01":
            raise ValueError("not EXR")
        f.read(4)
        boxes = {}
        while name := key(f):
            kind = key(f)
            size = struct.unpack("<I", f.read(4))[0]
            if (
                name in (b"displayWindow", b"dataWindow")
                and kind == b"box2i"
                and size == 16
            ):
                boxes[name] = struct.unpack("<4i", f.read(16))
            else:
                f.seek(size, 1)
        if len(boxes) != 2 or len(set(boxes.values())) != 1:
            raise ValueError("need uncropped EXR")
        a, b, x, y = boxes[b"dataWindow"]
        if a or b or not 4 <= x + 1 <= 16384 or not 4 <= y + 1 <= 16384:
            raise ValueError("check dimensions")
        return x + 1, y + 1


def render(src, dest, stops, view, layer, denoise=False):
    import bpy

    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("run with factory startup in background")
    size = dimensions(src)
    gain = factor(stops) - 1
    if dest.exists() or dest.suffix not in (".png", ".exr"):
        raise ValueError("need new PNG or EXR output")
    s = bpy.context.scene
    for ob in s.objects:
        if ob.type != "CAMERA":
            ob.hide_render = True
    s.render.engine = "CYCLES"
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.render.resolution_x, s.render.resolution_y = size
    s.render.resolution_percentage = 100
    s.view_settings.view_transform = view
    g = bpy.data.node_groups.new("Light adjustment", "CompositorNodeTree")
    s.compositing_node_group = g
    g.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    end = g.nodes.new("NodeGroupOutput")
    image = g.nodes.new("CompositorNodeImage")
    image.image = bpy.data.images.load(str(src.resolve()))

    def port(name):
        socket = image.outputs.get(name)
        if socket is None or not socket.enabled:
            raise ValueError("missing pass " + name)
        return socket

    def mix(mode, a, b, fac=1.0):
        n = g.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = mode
        n.clamp_factor = False
        n.clamp_result = False
        n.inputs[0].default_value = fac
        g.links.new(a, n.inputs[6])
        g.links.new(b, n.inputs[7])
        return n.outputs[2]

    value = port(layer)
    if layer == "Diffuse Direct":
        value = mix("MULTIPLY", value, port("Diffuse Color"))
    if denoise:
        clean = g.nodes.new("CompositorNodeDenoise")
        g.links.new(value, clean.inputs["Image"])
        value = clean.outputs["Image"]
    adjusted = mix("ADD", port("Combined"), value, gain)
    g.links.new(adjusted, end.inputs[0])
    fmt = s.render.image_settings
    if dest.suffix == ".exr":
        fmt.file_format = "OPEN_EXR"
        fmt.color_depth = "32"
        fmt.color_management = "OVERRIDE"
        fmt.linear_colorspace_settings.name = "ACEScg"
    else:
        fmt.file_format = "PNG"
        fmt.color_depth = "16"
    s.render.filepath = str(dest.resolve())
    bpy.ops.render.render(write_still=True)
    if not dest.is_file() or not dest.stat().st_size:
        raise ValueError("no output")
    print(
        "OUTPUT",
        size,
        layer,
        stops,
        view if dest.suffix == ".png" else fmt.linear_colorspace_settings.name,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--stops", type=float, required=True)
    p.add_argument("--view", choices=["AgX", "ACES 2.0", "Standard"], default="AgX")
    p.add_argument(
        "--layer", choices=["Diffuse Direct", "Emission"], default="Emission"
    )
    p.add_argument("--denoise", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    render(a.source, a.output, a.stops, a.view, a.layer, a.denoise)
