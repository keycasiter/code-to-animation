"""Track a convex reference patch and reject weak homographies. OpenCV is optional."""

import math


def valid(reference, quad, width, height):
    def areas(points):
        return [
            (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            for a, b, c in zip(points, points[1:] + points[:1], points[2:] + points[:2])
        ]

    if any(
        len(p) != 4 or any(not (0 <= x < width and 0 <= y < height) for x, y in p)
        for p in [reference, quad]
    ):
        return False
    a, b = areas(reference), areas(quad)
    return (
        all(math.isfinite(x) and x * a[0] > 0 and abs(x) >= 4 for x in a + b)
        and 0.1 <= sum(b) / sum(a) <= 10
    )


def track(anchor, current, quad):
    """Return corners and inlier diagnostics, or None to hold for review. Gray uint8 frames."""
    import cv2 as cv
    import numpy as np

    if anchor.shape != current.shape or anchor.ndim != 2:
        raise ValueError("expected equal grayscale frames")
    h, w = anchor.shape
    src = np.asarray(quad, np.float32)
    if not valid(src.tolist(), src.tolist(), w, h):
        raise ValueError("invalid reference region")
    mask = np.zeros_like(anchor)
    cv.fillConvexPoly(mask, src.astype(np.int32), 255)
    pts = cv.goodFeaturesToTrack(anchor, 250, 0.01, 5, mask=mask)
    if pts is None or len(pts) < 10:
        return None
    nxt, ok, _ = cv.calcOpticalFlowPyrLK(anchor, current, pts, None)
    # Repeated trim can attract individual tracks to a neighbouring motif.
    # Seed the fine pass with the coherent projective motion of the full patch.
    tracked = ok.ravel() > 0
    if tracked.sum() < 10:
        return None
    coarse, votes = cv.findHomography(pts[tracked], nxt[tracked], cv.RANSAC, 3.0)
    if coarse is None or votes.sum() < max(9, tracked.sum() * 0.4):
        return None
    guess = cv.perspectiveTransform(pts, coarse)
    nxt, ok, _ = cv.calcOpticalFlowPyrLK(
        anchor, current, pts, guess, flags=cv.OPTFLOW_USE_INITIAL_FLOW, maxLevel=1
    )
    back, again, _ = cv.calcOpticalFlowPyrLK(
        current,
        anchor,
        nxt,
        cv.perspectiveTransform(nxt, cv.invert(coarse)[1]),
        flags=cv.OPTFLOW_USE_INITIAL_FLOW,
        maxLevel=1,
    )
    good = ((ok * again).ravel() > 0) & (
        np.linalg.norm((back - pts).reshape(-1, 2), axis=1) < 1
    )
    if good.sum() < max(10, len(pts) * 0.45):
        return None
    H, keep = cv.findHomography(pts[good], nxt[good], cv.RANSAC, 1.5)
    if H is None or keep.sum() < max(9, good.sum() * 0.75):
        return None
    support = pts[good][keep.ravel() > 0]
    if cv.contourArea(cv.convexHull(support)) < 0.2 * cv.contourArea(src):
        return None
    corners = cv.perspectiveTransform(src[None], H)[0].tolist()
    if not valid(src.tolist(), corners, w, h):
        return None
    return dict(corners=corners, inliers=int(keep.sum()), features=len(pts))


def composite(frame, rgba, estimate):
    import cv2 as cv
    import numpy as np

    if estimate is None:
        raise ValueError("lost track")
    h, w = frame.shape[:2]
    y, x = rgba.shape[:2]
    src = [[0, 0], [x - 1, 0], [x - 1, y - 1], [0, y - 1]]
    dst = estimate["corners"]
    if not valid(dst, dst, w, h) or cv.contourArea(np.float32(dst), oriented=True) <= 0:
        raise ValueError("invalid destination")
    H = cv.getPerspectiveTransform(np.float32(src), np.float32(dst))
    layer = rgba.astype(np.float32)
    layer[:, :, :3] *= layer[:, :, 3:] / 255
    over = cv.warpPerspective(layer, H, (w, h))
    return (
        np.rint(frame * (1 - over[:, :, 3:] / 255) + over[:, :, :3])
        .clip(0, 255)
        .astype(np.uint8)
    )
