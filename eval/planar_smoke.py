"""Optional synthetic camera move. Measure corners on each frame before compositing."""

from pathlib import Path
import sys
import json
import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets import planar


def run(folder):
    folder.mkdir()
    rng = np.random.default_rng(240)
    env = np.full((450, 800, 3), (84, 61, 25), np.uint8)
    cv.rectangle(env, (142, 78), (658, 377), (39, 32, 21), -1)
    cv.rectangle(env, (135, 70), (650, 370), (173, 220, 246), -1)
    for i in range(136, 636, 26):
        for y in [72, 355]:
            cv.fillConvexPoly(
                env,
                np.array([[i, y], [i + 10, y], [i + 19, y + 12], [i + 9, y + 12]]),
                (52, 72, 205) if i % 52 == 32 else (111, 85, 32),
            )
    for _ in range(850):
        x, y = rng.integers([143, 88], [643, 350])
        cv.circle(env, (int(x), int(y)), int(rng.integers(1, 3)), (141, 189, 215), -1)
    cv.putText(
        env,
        "AIR MAIL",
        (182, 166),
        cv.FONT_HERSHEY_DUPLEX,
        1.4,
        (79, 59, 27),
        3,
        cv.LINE_AA,
    )
    cv.putText(
        env,
        "SKY  /  07",
        (184, 202),
        cv.FONT_HERSHEY_SIMPLEX,
        0.57,
        (68, 69, 162),
        1,
        cv.LINE_AA,
    )
    for y in [247, 275, 303]:
        cv.line(env, (184, y), (540, y), (103, 122, 157), 1)
    stamp = np.zeros((300, 515, 4), np.uint8)
    for radius in [58, 52]:
        cv.circle(stamp, (410, 98), radius, (47, 53, 171, 229), 3, cv.LINE_AA)
    cv.putText(
        stamp,
        "07",
        (376, 118),
        cv.FONT_HERSHEY_DUPLEX,
        1.59,
        (47, 53, 171, 237),
        3,
        cv.LINE_AA,
    )
    anchor = cv.cvtColor(env, cv.COLOR_BGR2GRAY)
    src = np.float32([[135, 70], [650, 70], [650, 370], [135, 370]])
    samples = []
    for i in range(48):
        t = 2 * np.pi * i / 48
        target = (
            src
            + np.float32([[21, -15], [12, 5], [17, 13], [28, 1]]) * np.sin(t)
            + np.float32([4, 7]) * np.cos(t)
        )
        frame = cv.warpPerspective(
            env,
            cv.getPerspectiveTransform(src, np.float32(target)),
            (800, 450),
            borderMode=cv.BORDER_REPLICATE,
        )
        guess = planar.track(anchor, cv.cvtColor(frame, cv.COLOR_BGR2GRAY), src)
        assert guess is not None, i
        error = np.linalg.norm(np.array(guess["corners"]) - target, axis=1).max()
        assert error < 2, (i, error)
        result = planar.composite(frame, stamp, guess)
        assert np.count_nonzero(result != frame) > 1000 and np.array_equal(
            result[:30], frame[:30]
        )
        if i in [12, 36]:
            cv.imwrite(str(folder / f"view-{i}.jpg"), np.hstack([frame, result]))
        samples.append(dict(frame=i, max_error=error, inliers=guess["inliers"]))
    assert planar.track(anchor, np.zeros_like(anchor), src) is None
    try:
        planar.composite(env, stamp, None)
    except ValueError:
        pass
    else:
        raise AssertionError("lost track was accepted")
    report = dict(
        opencv=cv.__version__,
        max_error=max(x["max_error"] for x in samples),
        lost_rejected=True,
        samples=samples,
    )
    (folder / "tracking.json").write_text(json.dumps(report, indent=2))
    print(report["max_error"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
