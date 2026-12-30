"""Blender look development and resource estimates. No bpy dependency at import."""

from math import isfinite, ceil
import re


def linear(color):
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("expected #RRGGBB")

    def decode(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return tuple(decode(int(color[i : i + 2], 16) / 255) for i in (1, 3, 5))


def budget(times, frames, bytes_per_frame, available, margin=1.25):
    if (
        not times
        or not all(isfinite(t) and t > 0 for t in times)
        or any(
            type(n) is not int or n < 0 for n in (frames, bytes_per_frame, available)
        )
        or not frames * bytes_per_frame
        or margin < 1
        or not isfinite(margin)
    ):
        raise ValueError("invalid timing, frame count or disk allowance")
    size = ceil(bytes_per_frame * frames * margin)
    return dict(
        seconds=ceil(sum(times) / len(times) * frames * margin),
        bytes=size,
        fits=size <= available,
    )


def material(name, color, finish, scale=48):
    """Blender 4+ stylized surfaces. Object coordinates follow the unscaled mesh."""
    from .studio import surface

    presets = {
        "enamel": (0.27, 0.18, 0.0, 0.42, 0.0),
        "felt": (0.82, 0, 0.24, 0.0, 0.52),
        "ceramic": (0.21, 0.0, 0.023, 0.31, 0.0),
        "brass": (0.29, 0.92, 0.06, 0.08, 0.0),
        "glass": (0.07, 0.0, 0.0, 0.0, 0.0),
    }
    if finish not in presets:
        raise ValueError("unknown surface recipe")
    rough, metal, grain, coat, sheen = presets[finish]
    mat = surface(name, linear(color), rough, metal, grain, scale)
    nodes = mat.node_tree.nodes
    for node in nodes:
        if node.type == "BUMP":
            node.inputs["Distance"].default_value = 0.0015
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Sheen Weight"].default_value = sheen
    if finish == "glass":
        shader.inputs["Transmission Weight"].default_value = 1
        shader.inputs["IOR"].default_value = 1.48
    return mat


def layers(scene, layer):
    """Enable scene-linear multilayer EXR on a copy. Overrides that copy's output format."""
    for key in (
        "z",
        "normal",
        "vector",
        "emit",
        "diffuse_direct",
        "diffuse_color",
        "glossy_direct",
        "cryptomatte_object",
    ):
        setattr(layer, "use_pass_" + key, True)
    fmt = scene.render.image_settings
    if hasattr(fmt, "media_type"):
        fmt.media_type = "MULTI_LAYER_IMAGE"
    fmt.file_format = "OPEN_EXR_MULTILAYER"
    fmt.color_depth = "32"
    fmt.exr_codec = "ZIP"
