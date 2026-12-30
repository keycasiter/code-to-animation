"""Optional local probes for short shots. Coordinates are in delivered image pixels."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageFilter, ImageStat


def variant_compare(draw, options, **change):
    """Return a side-by-side plates.movie callback. draw(i, t, **options) must be pure."""
    if len(change) != 1:
        raise ValueError("vary exactly one option")
    key, value = next(iter(change.items()))
    if key not in options or options[key] == value:
        raise ValueError("change one existing option")
    left = deepcopy(options)
    right = deepcopy({**options, **change})

    def pair(i, t):
        a = draw(i, t, **deepcopy(left)).copy()
        b = draw(i, t, **deepcopy(right))
        if a.mode != "RGB" or b.mode != "RGB" or a.size != b.size:
            raise ValueError("render both sides at the same RGB size")
        out = Image.new("RGB", (a.width * 2, a.height))
        out.paste(a, (0, 0))
        out.paste(b, (a.width, 0))
        return out

    return pair


def seek_probe(render, k, later, start=0):
    """Test exact repeatability of raw RGB(A)/L frames or canonical state bytes."""
    if not all(type(f) is int for f in (start, k, later)) or not 0 <= start < k < later:
        raise ValueError("choose a moving interior frame and a later valid frame")
    trace = []
    for f in (start, k, later, k, start):
        item = render(f)
        if isinstance(item, Image.Image) and item.mode in ("RGB", "RGBA", "L"):
            payload = repr((item.size, item.mode)).encode() + item.tobytes()
        elif isinstance(item, bytes) and item:
            payload = item
        else:
            raise TypeError("expected raw RGB, RGBA, L or non-empty bytes")
        trace.append((f, sha256(payload).hexdigest()))
    status = "repeatable"
    if trace[0] != trace[4] or trace[1] != trace[3]:
        status = "drift"
    elif len({d for _, d in trace}) == 1:
        status = "unchanged"
    return dict(status=status, trace=trace)


def motion_competition(samples):
    """Compare two isolated RGB passes on identical mattes, one consecutive shot."""
    last = None
    rows = []
    for f, primary, other in samples:
        if (
            type(f) is not int
            or f < 0
            or primary.size != other.size
            or primary.mode != "RGB"
            or other.mode != "RGB"
        ):
            raise ValueError("expected frame number and two matching RGB layers")
        if last is not None:
            if f != last[0] + 1 or primary.size != last[1].size:
                raise ValueError("use consecutive frames of one shot")
            values = []
            for a, b in ((primary, last[1]), (other, last[2])):
                delta = ImageChops.difference(a, b)
                values.append(sum(ImageStat.Stat(delta).mean) / 3)
            rows.append((f, *values))
        last = (f, primary.copy(), other.copy())
    if not rows:
        raise ValueError("at least two frames required")

    def peaks(col):
        largest = max(row[col] for row in rows)
        return [row[0] for row in rows if largest > 0 and row[col] == largest]

    one, two = peaks(1), peaks(2)
    return dict(
        primary=one, other=two, common=sorted(set(one) & set(two)), changes=rows
    )


def visibility_review(image, subject, visible=None, *, width=None):
    """Visible fraction at source size and gray edge separation at playback size."""
    if image.mode != "RGB":
        raise ValueError("use the delivered RGB frame")

    def binary(mask):
        if mask.size != image.size or mask.mode != "L":
            raise ValueError("expected matching L mask")
        return mask.point(lambda v: 255 if v >= 128 else 0)

    full = binary(subject)
    area = full.histogram()[255]
    if not area:
        raise ValueError("empty subject")
    seen = full if visible is None else ImageChops.darker(full, binary(visible))
    fraction = seen.histogram()[255] / area
    if width is not None:
        if type(width) is not int or not 1 <= width <= image.width:
            raise ValueError("use a positive playback width up to source size")
        size = (width, max(1, round(image.height * width / image.width)))
        image = image.resize(size, Image.Resampling.LANCZOS)
        seen = binary(seen.resize(size, Image.Resampling.BOX))
    outer = ImageChops.subtract(seen.filter(ImageFilter.MaxFilter(3)), seen)
    inner = ImageChops.subtract(seen, seen.filter(ImageFilter.MinFilter(3)))
    gap = None
    if inner.getbbox() and outer.getbbox():
        gray = image.convert("L")
        gap = abs(
            ImageStat.Stat(gray, inner).mean[0] - ImageStat.Stat(gray, outer).mean[0]
        )
    return dict(
        visible=fraction if visible is not None else None,
        width=image.width,
        gray_gap=gap,
        footprint=seen.histogram()[255],
    )


def shot_proof(video, frames):
    """Extract requested zero-based decode indices from a local video, never substitute."""
    path = Path(video)
    indices = list(frames)
    if (
        not path.is_file()
        or not indices
        or len(indices) > 32
        or any(type(i) is not int or i < 0 for i in indices)
        or indices != sorted(set(indices))
    ):
        raise ValueError("use a local video and 1–32 strictly increasing frame indices")
    select = "+".join(f"eq(n,{i})" for i in indices)
    with TemporaryDirectory() as tmp:
        run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(path.resolve()),
                "-map",
                "0:v:0",
                "-vf",
                f"select='{select}'",
                "-fps_mode",
                "passthrough",
                "-frames:v",
                str(len(indices)),
                str(Path(tmp) / "%04d.png"),
            ],
            check=True,
        )
        files = sorted(Path(tmp).glob("*.png"))
        if len(files) != len(indices):
            raise ValueError("requested frame outside decoded range")
        result = {}
        for f, file in zip(indices, files):
            with Image.open(file) as decoded:
                result[f] = decoded.convert("RGB")
        return result


def cue_windows(samples, thresholds):
    """Inclusive spans of measured cues in one continuous, zero-based shot window.

    Each (frame, mapping) must include every channel. Gaps and overlaps describe
    threshold crossings, never comprehension, causality or visual quality.
    """
    from math import isfinite

    if not thresholds or any(not isfinite(x) or x <= 0 for x in thresholds.values()):
        raise ValueError("supply a positive finite threshold per channel")

    def mark(spans, frame):
        if spans and spans[-1][1] == frame - 1:
            spans[-1] = (spans[-1][0], frame)
        else:
            spans.append((frame, frame))

    active = {key: [] for key in thresholds}
    gaps, overlaps = [], []
    previous = None
    for frame, values in samples:
        if (
            type(frame) is not int
            or frame < 0
            or (previous is not None and frame != previous + 1)
        ):
            raise ValueError("expected consecutive frame indices")
        if values.keys() != thresholds.keys():
            raise ValueError("measure every declared channel and no others")
        count = 0
        for key, x in values.items():
            if not isfinite(x) or x < 0:
                raise ValueError("expected finite non-negative measurements")
            if x >= thresholds[key]:
                mark(active[key], frame)
                count += 1
        if count == 0:
            mark(gaps, frame)
        elif count > 1:
            mark(overlaps, frame)
        previous = frame
    if previous is None:
        raise ValueError("empty observation window")
    return dict(active=active, gaps=gaps, overlaps=overlaps)


def paired_flags(
    frames,
    protected,
    *,
    delta=48,
    flash_area=0.70,
    protected_area=0.15,
    peripheral_change=0.009,
):
    """Locate changes between registered RGB frame pairs, not inferred human attention.

    Regions use half-open bounds. Test isolated global bright/dark changes only
    with two neighbours. A global change masks local differences for that frame.
    """
    if (
        type(delta) is not int
        or not 1 <= delta <= 255
        or any(not 0 < x <= 1 for x in (flash_area, protected_area, peripheral_change))
    ):
        raise ValueError("invalid area or luma threshold")
    x, y, r, b = protected
    if not all(type(v) is int for v in protected):
        raise ValueError("integer bounds required")
    inside = (r - x) * (b - y)
    flags = dict(flash=[], cover=[], motion=[])
    previous = None
    global_change = []
    size = None

    def count(diff):
        return sum(diff.histogram()[delta:])

    for f, (baseline, current) in enumerate(frames):
        if size is None:
            size = baseline.size
            w, h = size
            outside = w * h - inside
            if not (0 <= x < r <= w and 0 <= y < b <= h and outside > 0):
                raise ValueError("choose a strict subregion")
        if (
            baseline.size != size
            or current.size != size
            or baseline.mode != "RGB"
            or current.mode != "RGB"
        ):
            raise ValueError("align RGB inputs to one canvas")
        a, c = baseline.convert("L"), current.convert("L")
        bright = ImageChops.subtract(c, a)
        dark = ImageChops.subtract(a, c)
        # Near black/white, only a subset of the canvas can move by delta.
        # A single disappearing light must not suppress local evidence.
        hist = a.histogram()

        def broad(diff, eligible):
            hits = count(diff)
            if hits >= w * h * flash_area:
                return True
            if hits < max(w * h * 0.08, eligible * flash_area):
                return False
            quadrants = (
                (i, j, k, l)
                for i, k in ((0, w // 2), (w // 2, w))
                for j, l in ((0, h // 2), (h // 2, h))
            )
            return sum(count(diff.crop(box)) >= w * h * 0.005 for box in quadrants) >= 3

        wide = broad(bright, sum(hist[: 256 - delta])) or broad(dark, sum(hist[delta:]))
        global_change.append(wide)
        if wide:
            previous = None
            continue
        residual = ImageChops.lighter(bright, dark)
        if count(residual.crop(protected)) >= inside * protected_area:
            flags["cover"].append(f)
        if previous is not None:
            # |(c-a) - (prev_c-prev_a)|. Opposite signs add, clipped at 255.
            pos, neg = previous
            change = ImageChops.difference(
                ImageChops.add(bright, neg), ImageChops.add(dark, pos)
            )
            change.paste(0, protected)
            if count(change) >= outside * peripheral_change:
                flags["motion"].append(f)
        previous = bright, dark
    if len(global_change) < 3:
        raise ValueError("need at least three aligned pairs")
    flags["flash"] = [
        i
        for i in range(1, len(global_change) - 1)
        if global_change[i] and not global_change[i - 1] and not global_change[i + 1]
    ]
    return flags


def paired_video(reference, delivered, protected, **thresholds):
    """Compare short, registered local clips with identical decoded presentation times."""
    import json
    import subprocess
    from contextlib import closing
    from fractions import Fraction

    def timing(path):
        if not path.is_file():
            raise ValueError("local video required")
        probe = run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,time_base:frame=pts",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
        )
        if probe.returncode or probe.stderr:
            raise ValueError("failed to probe video")
        try:
            data = json.loads(probe.stdout)
            video = data["streams"][0]
            unit = Fraction(video["time_base"])
            times = [int(frame["pts"]) * unit for frame in data["frames"]]
            size = video["width"], video["height"]
        except (KeyError, IndexError, ValueError, ZeroDivisionError) as exc:
            raise ValueError("missing video timestamps") from exc
        if len(times) < 3 or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("need three or more strictly ordered frames")
        return size, times

    paths = [Path(x).resolve() for x in (reference, delivered)]
    size, pts = timing(paths[0])
    if (size, pts) != timing(paths[1]):
        raise ValueError("different canvas, frame count or presentation times")

    def frames(path):
        length = size[0] * size[1] * 3
        with subprocess.Popen(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-noautorotate",
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ],
            stdout=subprocess.PIPE,
        ) as proc:
            try:
                for _ in pts:
                    pixels = proc.stdout.read(length)
                    if len(pixels) != length:
                        raise ValueError("short video decode")
                    yield Image.frombytes("RGB", size, pixels)
                if proc.stdout.read(1) or proc.wait():
                    raise ValueError("unexpected frames or failed decode")
            finally:
                if proc.poll() is None:
                    proc.kill()

    with closing(frames(paths[0])) as left, closing(frames(paths[1])) as right:
        return paired_flags(zip(left, right, strict=True), protected, **thresholds)
