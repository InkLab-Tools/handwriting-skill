"""Fit labeled PDF strokes to common dimensions and match median pen width."""

import math

import cv2
import numpy as np
import pyclipper as pc
from skimage.morphology import skeletonize

# Generic proportions in units of 1/100 of the cap height.
# Every character can be tuned through the caller's local metrics map.
widths = dict.fromkeys("abcdefghijklmnopqrstuvwxyz", 60)
widths.update(dict.fromkeys("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 75))
widths.update(dict.fromkeys("0123456789", 60))
widths.update(
    {
        "i": 20,
        "l": 18,
        "r": 45,
        "s": 50,
        "m": 90,
        "w": 86,
        "I": 40,
        "J": 55,
        "M": 90,
        "W": 100,
        "1": 22,
    }
)
extra = {
    "∈": (63, 78, 0),
    ".": (15, 16, 0),
    ",": (25, 33, 17),
    "+": (70, 68, -10),
    "-": (65, 15, -36),
    "=": (66, 42, -19),
    "<": (64, 58, -13),
    ">": (64, 58, -13),
    "≤": (68, 75, -2),
    "≥": (68, 75, -2),
    "(": (39, 105, 9),
    ")": (39, 105, 9),
    "*": (77, 83, -8),
    "/": (48, 94, 5),
    "%": (91, 94, 0),
    "[": (35, 106, 7),
    "]": (35, 106, 7),
    "≈": (74, 50, -13),
    "{": (41, 109, 12),
    "}": (41, 109, 12),
}


def metrics(ch):
    w, h, dy = extra.get(ch, (widths.get(ch), 100, 0))
    if ch in "acemnorsuvwxz":
        h = 64
    if ch in "bdhkl":
        h = 102
    if ch in "ij":
        h = 92 if ch == "i" else 141
    if ch == "j":
        dy = 52
        w = 35
    if ch in "gpqy":
        h, dy = 119, 54
    if ch == "t":
        h = 86
    if ch in "0123456789":
        h = 91
    if ch == "Y":
        dy = 9
    if ch == "f":
        w, h, dy = 59, 137, 40
    if w is None:
        raise ValueError(f"Specify metrics for {ch!r}")
    return w, h, dy


def getpaths(a):
    cont = []
    for z in a:
        if len(z) == 2:
            points = [z]
            cont.append(points)
        elif len(z) == 4:
            points.append(z[-2:])
        else:
            x0, y0 = points[-1]
            x1, y1, x2, y2, x3, y3 = z
            steps = max(
                2,
                min(
                    20,
                    int(
                        (math.hypot(x3 - x0, y3 - y0) + math.hypot(x2 - x1, y2 - y1))
                        * 0.48
                    )
                    + 1,
                ),
            )
            for i in range(1, steps + 1):
                t = i / steps
                s = 1 - t
                points.append(
                    [
                        s**3 * p + 3 * s * s * t * q + 3 * s * t * t * r + t**3 * v
                        for p, q, r, v in ((x0, x1, x2, x3), (y0, y1, y2, y3))
                    ]
                )
    polys = [
        [(round(100 * x), round(100 * y)) for x, y in poly]
        for poly in cont
        if len(poly) >= 3
    ]
    return [
        p
        for p in pc.SimplifyPolygons(polys, pc.PFT_NONZERO)
        if abs(pc.Area(p)) > 100000
    ]


def offset(polys, amt):
    if abs(amt) < 0.04:
        return polys
    po = pc.PyclipperOffset(2, 6)
    po.AddPaths(polys, pc.JT_ROUND, pc.ET_CLOSEDPOLYGON)
    return [p for p in po.Execute(amt * 100) if abs(pc.Area(p)) > 10000]


def measure(polys):
    s = 4
    if not polys:
        raise ValueError("Empty outline. Check stroke IDs and glyph dimensions.")
    width, height = np.ceil(
        np.max([np.max(p, axis=0) for p in polys], axis=0) / 100
    ).astype(int)
    mat = np.zeros(((height + 24) * s, (width + 24) * s), np.uint8)
    v = [np.round(np.asarray(p) * (s / 100) + 10 * s).astype(np.int32) for p in polys]
    cv2.fillPoly(mat, v, 1)
    d = cv2.distanceTransform(mat, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    radius = d[skeletonize(mat > 0)]
    return float((np.median(radius) * 2 - 0.85) / s)


def convert(poly, w, h):
    clean = pc.CleanPolygons(poly, 7)
    if not any(clean):
        raise ValueError("Contour collapsed. Try a different sample.")
    coords = [(x * 0.01, y * 0.01) for a in clean for x, y in a]
    l = min(x for x, y in coords)
    r = max(x for x, y in coords)
    t = min(y for x, y in coords)
    b = max(y for x, y in coords)
    # Recenter the adjusted contours within the original character cell.
    xoff = (w - r - l) * 0.5
    yoff = (h - b - t) * 0.5
    out = []
    for p in clean:
        if len(p) < 3 or abs(pc.Area(p)) < 2300:
            continue
        q = [[round(x * 0.01 + xoff, 2), round(y * 0.01 + yoff, 2)] for x, y in p]
        out.append(q[0])
        for m, n in zip(q, q[1:] + q[:1]):
            out.append(m + n)
    return out


def bounds(seq):
    points = np.asarray([x for segment in seq for x in segment]).reshape(-1, 2)
    return (*points.min(axis=0), *points.max(axis=0))


def resize(seq, w, h):
    x0, y0, x1, y1 = bounds(seq)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("Stroke group has no area")
    return [
        [
            float((n - (x0, y0)[i % 2]) * (w / (x1 - x0), h / (y1 - y0))[i % 2])
            for i, n in enumerate(t)
        ]
        for t in seq
    ]


def calibrate(c, variants, cell, pen):
    """Keep slight aspect variation across samples. Calibrate each whole glyph."""
    width, h, dy = cell
    if not (0 < width <= 400 and 0 < h <= 400 and abs(dy) <= 400):
        raise ValueError("Invalid cell dimensions")
    result = []
    widths = []
    for _, seq in variants:
        x0, y0, x1, y1 = bounds(seq)
        aspect = (x1 - x0) / max(1e-6, y1 - y0)
        widths.append(width * (0.79 + 0.21 * min(1.5, max(0.56, aspect * h / width))))
    for (label, seq), candidate in zip(variants, widths):
        w = round(float(0.7 * np.median(widths) + 0.3 * candidate), 2)
        polys = getpaths(resize(seq, w, h))
        goal = pen * {".": 1.2, ",": 0.98, "%": 0.76, "*": 0.88, "≈": 0.92}.get(c, 1)
        # An outward offset adds to the width on both sides of the stroke.
        delta = float(np.clip((goal - measure(polys)) / 2, -3.4, 3.8))
        adjusted = offset(polys, delta) or polys
        error = goal - measure(adjusted)
        if abs(error) > 0.45 and abs(delta) < 3.3:
            adjusted = (
                offset(polys, float(np.clip(delta + 0.42 * error, -3.4, 3.8)))
                or adjusted
            )
        result.append([w, h, dy, label, convert(adjusted, w, h)])
    return result
