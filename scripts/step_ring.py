"""Create a full-revolution mechanical ring, then import and inspect the STEP solid."""

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path


def compare(expected, actual, tolerance):
    if (
        len(expected) != 3
        or len(actual) != 3
        or not (0 < tolerance < math.inf)
        or not all(0 < v < math.inf for v in [*expected, *actual])
    ):
        raise ValueError("invalid mechanical bounds")
    delta = max(abs(a - b) for a, b in zip(expected, actual))
    if delta > tolerance:
        raise ValueError("size outside tolerance")
    return delta


def write(points, output, tolerance=0.01):
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax1
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
    try:
        import optics
    finally:
        sys.path.pop(0)
    spec = optics.profile(points)
    wire = BRepBuilderAPI_MakePolygon()
    for r, z in spec["points"]:
        wire.Add(gp_Pnt(r, 0, z))
    wire.Close()
    face = BRepBuilderAPI_MakeFace(wire.Wire()).Face()
    solid = BRepPrimAPI_MakeRevol(
        face, gp_Ax1(gp_Pnt(), gp_Dir(0, 0, 1)), math.tau
    ).Shape()
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        path = Path(folder) / "part.step"
        writer = STEPControl_Writer()
        if (
            writer.Transfer(solid, STEPControl_AsIs) != IFSelect_RetDone
            or writer.Write(str(path)) != IFSelect_RetDone
        ):
            raise ValueError("STEP export failed")
        reader = STEPControl_Reader()
        if (
            reader.ReadFile(str(path)) != IFSelect_RetDone
            or reader.TransferRoots() != 1
        ):
            raise ValueError("STEP read failed")
        part = reader.OneShape()
        solids = TopExp_Explorer(part, TopAbs_SOLID)
        if not solids.More() or not BRepCheck_Analyzer(part).IsValid():
            raise ValueError("not a valid solid")
        solids.Next()
        if solids.More():
            raise ValueError("unexpected compound")
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(part, box, False, False)
        limits = box.Get()
        actual = [limits[i + 3] - limits[i] for i in range(3)]
        error = compare(spec["size"], actual, tolerance)
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(part, props)
        if not math.isclose(props.Mass(), spec["volume"], rel_tol=1e-6):
            raise ValueError("volume mismatch")
        with output.open("xb") as f:
            f.write(path.read_bytes())
    return dict(
        size_mm=actual,
        max_delta_mm=error,
        volume_mm3=props.Mass(),
        expected_mm3=spec["volume"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(write(json.loads(args.section.read_text()), args.output)))
