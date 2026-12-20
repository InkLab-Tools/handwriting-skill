"""Compose a vector PDF from local ink samples and a UTF-8 layout file."""

import argparse
import json
import math
import random
from pathlib import Path

import fitz


def pdfobject(doc, head, content):
    n = doc.get_new_xref()
    doc.update_object(n, head)
    doc.update_stream(n, content.encode("ascii"))
    return n


def shape(doc, entry, pen):
    w, h, _, _, seq = entry
    # Outlines have matched stroke weights. Only small indices need optical compensation.
    data = "1 J 1 j %.2f w\n" % pen
    for a in seq:
        data += " ".join("%g" % v for v in a) + {2: " m ", 4: " l ", 6: " c "}[len(a)]
    data += " B" if pen else " f"
    return pdfobject(
        doc,
        "<< /Type /XObject /Subtype /Form /BBox [-8 -8 %g %g] /Resources << >> >>"
        % (w + 8, h + 8),
        data,
    )


class Hand(random.Random):
    """Cycle local samples without repeating the last one at a cycle boundary."""

    def __init__(self, seed):
        super().__init__(seed)
        self.remaining = {}
        self.last = {}

    def pick(self, c, bank):
        choices = self.remaining.setdefault(c, [])
        if not choices:
            choices.extend(range(len(bank[c])))
            self.shuffle(choices)
            if len(choices) > 1 and choices[-1] == self.last.get(c):
                choices[0], choices[-1] = choices[-1], choices[0]
        self.last[c] = choices.pop()
        return self.last[c]


def vary_outline(entry, randomizer):
    """Warp the two sides of a stroke together, leaving counters and crossings intact."""
    w, h, dy, key, seq = entry
    r = randomizer.uniform
    a, b, c, d = (r(-1, 1) for _ in range(4))
    phase, tilt = r(-math.pi, math.pi), r(-math.pi, math.pi)
    ax = r(1.35, 2.25) * min(h / 78, 1.15)
    ay = r(1.1, 1.85) * min(w / 65, 1.15)

    # Orthogonal smooth shears preserve area. The small final adjustment varies the bowl.
    def warp(x, y):
        u, v = x / w - 0.5, y / h - 0.5
        x += ax * (math.sin(phase + 4.25 * v) - 0.35 * math.sin(phase)) + a * 3.6 * v
        y += (
            ay * (math.sin(tilt + 4.15 * (x / w - 0.5)) - 0.35 * math.sin(tilt))
            + b * 2.1 * u
        )
        x += min(1, w / 55) * c * 5.4 * u * v
        y += d * min(1, h / 75) * 1.65 * v * math.cos(4 * u)
        return [round(x, 2), round(y, 2)]

    out = []
    for seg in seq:
        if len(seg) == 4:
            x, y, X, Y = seg
            # Subdivide long straight strokes so they acquire a slight bow as well.
            count = max(1, math.ceil(math.hypot(X - x, Y - y) / 11))
            last = warp(x, y)
            for k in range(1, count + 1):
                pt = warp(x + (X - x) * k / count, y + (Y - y) * k / count)
                out.append(last + pt)
                last = pt
        else:
            out.append(
                [n for i in range(0, len(seg), 2) for n in warp(*seg[i : i + 2])]
            )
    return [w, h, dy, key, out]


def block(t, i):
    if i >= len(t):
        raise ValueError("Missing argument in " + t)
    if t[i] != "{":
        return t[i], i + 1
    n = 1
    for k in range(i + 1, len(t)):
        n += (t[k] == "{") - (t[k] == "}")
        if not n:
            return t[i + 1 : k], k + 1
    raise ValueError("Unclosed group in " + t)


def layout(t, rng, bank, size=1):
    # Positions use a capital-height unit, positive y downward.
    x = 0
    out = []
    i = 0
    drift = 0

    def add(a, x0, y0):
        out.extend((g, u + x0, v + y0, w, h, b) for g, u, v, w, h, b in a)

    def line(a, b, c, d, wt=0.095):
        out.append((None, a, b, c - a, d - b, wt * size))

    while i < len(t):
        c = t[i]
        i += 1
        if c == " ":
            x += size * rng.uniform(0.49, 0.59)
            continue
        if c in "_^":
            offset = x
            while True:
                val, i = block(t, i)
                a, width = layout(val, rng, bank, size * 0.67)
                add(a, offset, size * (0.34 if c == "_" else -0.69))
                x = max(x, offset + width)
                if i == len(t) or t[i] not in "_^":
                    break
                c = t[i]
                i += 1
            continue
        if c in "∑÷":
            a, i = block(t, i)
            b, i = block(t, i)
            if c == "÷":
                A, wa = layout(a, rng, bank, size * 0.80)
                B, wb = layout(b, rng, bank, size * 0.80)
                w = max(wa, wb) + size * 0.21
                depth = max(
                    [0]
                    + [v + bank[g[0]][g[1]][1] * h for g, u, v, _, h, beta in A if g]
                )
                add(A, x + (w - wa) / 2, -0.78 * size - max(0, depth - 0.12 * size))
                add(B, x + (w - wb) / 2, 0.61 * size)
                line(x, -0.41 * size, x + w, -0.44 * size, 0.084)
            else:
                A, wa = layout(a, rng, bank, size * 0.57)
                B, wb = layout(b, rng, bank, size * 0.57)
                w = max(wa, wb, 1.08 * size)
                cx = x + w / 2
                add(A, x + (w - wa) / 2, 0.92 * size)
                add(B, x + (w - wb) / 2, -1.32 * size)
                pts = [
                    (0.44, -1.09),
                    (-0.47, -1.06),
                    (0.12, -0.49),
                    (-0.45, 0.18),
                    (0.48, 0.11),
                ]
                for (u, v), (m, n) in zip(pts, pts[1:]):
                    line(cx + u * size, v * size, cx + m * size, n * size)
            x += w + 0.15 * size
            continue
        if c in "¯ˆ":
            val, i = block(t, i)
            a, w = layout(val, rng, bank, size)
            add(a, x, 0)
            if c == "¯":
                line(x, -1.23 * size, x + w * 0.92, -1.26 * size)
            else:
                line(x, -1.22 * size, x + w * 0.43, -1.48 * size)
                line(x + w * 0.43, -1.48 * size, x + w * 0.85, -1.23 * size)
            x += w
            continue
        if c in (":", "'", "·", "⇒", "→", "#"):
            if c == ":":
                for y in (-0.1, -0.58):
                    line(x, y * size, x + 0.01 * size, (y + 0.02) * size, 0.155)
                x += 0.35 * size
            elif c == "'":
                line(x, -0.79 * size, x + 0.1 * size, -1.12 * size, 0.12)
                x += 0.27 * size
            elif c == "·":
                line(x, -0.4 * size, x + 0.015 * size, -0.39 * size, 0.16)
                x += 0.35 * size
            elif c == "#":
                for u in (0.17, 0.54):
                    line(x + size * u, 0, x + size * (u + 0.13), -size * 0.9)
                for v in (-0.25, -0.62):
                    line(x, size * v, x + size * 0.8, size * (v - 0.05))
                x += 1.0 * size
            else:
                for b in [-0.26, -0.54] if c == "⇒" else [-0.4]:
                    line(x, size * b, x + size * 1.34, size * (b - 0.04))
                line(x + size * 1.11, -size * 0.8, x + size * 1.58, -size * 0.43)
                line(x + size * 1.58, -size * 0.43, x + size * 1.1, -size * 0.09)
                x += 1.84 * size
            continue
        if c not in bank:
            raise ValueError("Missing glyph " + repr(c) + " in " + t)
        k = (
            rng.pick(c, bank)
            if isinstance(rng, Hand) and c.isalnum()
            else rng.randrange(len(bank[c]))
        )
        w, h, dy, _, _ = bank[c][k]
        sy = size * 0.01 * rng.uniform(0.978, 1.022)
        sx = size * 0.01 * rng.uniform(0.975, 1.025)
        drift = drift * 0.82 + rng.uniform(-0.022, 0.022)
        angle = rng.uniform(-0.038, 0.029)
        out.append(
            (
                (c, k),
                x,
                (dy - h) * sy + size * (drift + rng.uniform(-0.016, 0.016)),
                sx,
                sy,
                angle,
            )
        )
        gap = 0.128 if c not in "ilj1.," else 0.193
        if c in "=+-<>≤≥≈":
            gap = 0.19
        if c in "ft":
            gap = 0.095
        x += sx * w + size * (gap + rng.uniform(-0.032, 0.032))
    return out, x


def render(spec, dest, base, profile):
    bank = profile
    if not spec.get("pages"):
        raise ValueError("Layout needs at least one page")
    doc = fitz.open()
    cache = {}
    sources = {}
    seed = spec.get("seed", 42)
    varied = spec.get("vary_letters", True)
    rng = Hand(seed) if varied else random.Random(seed)
    strokes = random.Random(str(seed) + "-outline")
    W, H = spec.get("paper", [612, 792])
    doc.set_metadata(
        {
            "title": spec.get("title", "Handwriting"),
            "author": spec.get("author", ""),
            "creator": "Handwriting from PDF | vector composition",
        }
    )
    for pn, items in enumerate(spec["pages"], 1):
        p = doc.new_page(width=W, height=H)
        data = "q 0 g 0 G 1 J 1 j\n"
        used = set()
        for it in items:
            if it[0] == "clip":
                _, src, page, rect, x, y, width = it
                if src not in sources:
                    sources[src] = fitz.open(base / src)
                if not 1 <= page <= len(sources[src]):
                    raise ValueError("Invalid source page")
                r = fitz.Rect(rect)
                if r.is_empty or not sources[src][page - 1].rect.contains(r):
                    raise ValueError("Invalid source rectangle")
                target = fitz.Rect(x, y, x + width, y + width * r.height / r.width)
                if not p.rect.contains(target):
                    raise ValueError("Clip out of page")
                p.show_pdf_page(target, sources[src], page - 1, clip=r)
                continue
            if it[0] == "brace":
                _, x, y, h = it
                if h <= 0 or x < 2 or x + 7 >= W or y < 1 or y + h >= H:
                    raise ValueError("Brace out of page")
                data += f"q 1 0 0 -1 {x} {H - y} cm 1.12 w 6 0 m -1 0 6 {h * 0.45} -1 {h * 0.5} c 5 {h * 0.53} -1 {h} 6 {h} c S Q\n"
                continue
            x, y, size, t, *opt = it
            if size <= 0 or x < 0 or x >= W or not 0 < y < H:
                raise ValueError("Invalid line position or size")
            a, width = layout(t, rng, bank)
            maxw = opt[0] if opt else W - x - 24
            if maxw <= 0:
                raise ValueError("Nonpositive line width")
            scale = min(size, maxw / width) if width else size
            if scale < size * 0.82:
                print("Tight line", pn, round(scale / size, 2), t)
            if len(opt) > 1 and opt[1] == "center":
                x += (maxw - scale * width) / 2
            slope = rng.uniform(-0.003, 0.0025)
            for g, u, v, sx, sy, b in a:
                X = x + u * scale
                Y = y + (v + u * slope) * size
                if g is None:
                    data += "%.3f w %.2f %.2f m %.2f %.2f l S\n" % (
                        size * b,
                        X,
                        H - Y,
                        X + sx * scale,
                        H - Y - sy * size,
                    )
                    continue
                rel = round((sx + sy) * 50, 1)
                pen = 0 if rel >= 0.95 else min(4.0, 6.7 * (1 / max(0.1, rel) - 1))
                key = (g, pen)
                entry = bank[g[0]][g[1]]
                if varied and g[0].isalnum():
                    n = shape(doc, vary_outline(entry, strokes), pen)
                else:
                    if key not in cache:
                        cache[key] = shape(doc, entry, pen)
                    n = cache[key]
                used.add(n)
                w, h = bank[g[0]][g[1]][:2]
                T = scale * sx
                V = size * sy
                if not (X >= 1 and X + T * w < W - 1 and Y > 1 and Y + V * h < H - 1):
                    raise ValueError(f"Out of bounds p{pn} {t}")
                data += "q %.6f %.6f %.6f %.6f %.3f %.3f cm /ink%d Do Q\n" % (
                    T,
                    -T * b,
                    -V * b,
                    -V,
                    X + V * b * h * 0.67,
                    H - Y + T * b * w * 0.5,
                    n,
                )
        res = int(doc.xref_get_key(p.xref, "Resources")[1].split()[0])
        names = " ".join("/ink%d %d 0 R" % (n, n) for n in sorted(used))
        typ, old = doc.xref_get_key(res, "XObject")
        if typ == "xref":
            old = doc.xref_object(int(old.split()[0]))
        prior = old.strip()[2:-2] if typ in ("dict", "xref") else ""
        doc.xref_set_key(res, "XObject", "<< " + prior + " " + names + " >>")
        streams = p.get_contents() + [pdfobject(doc, "<<>>", data + "Q")]
        doc.xref_set_key(
            p.xref, "Contents", "[" + " ".join("%d 0 R" % n for n in streams) + "]"
        )
    doc.save(dest, garbage=4, deflate=True)
    for s in sources.values():
        s.close()
    doc.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", type=Path)
    ap.add_argument("layout", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    if args.output.exists():
        ap.error("Choose a fresh output filename.")
    render(
        json.loads(args.layout.read_text(encoding="utf-8")),
        args.output,
        args.layout.resolve().parent,
        json.loads(args.profile.read_text(encoding="utf-8")),
    )
