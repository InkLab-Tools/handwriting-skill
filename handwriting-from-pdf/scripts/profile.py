"""Create a handwriting profile from explicitly selected vector PDF strokes."""

import argparse
import json
from pathlib import Path

import fitz
import pyclipper as pc
from outlines import bounds, calibrate, metrics


def outline_stroke(seq, width):
    """Expand unfilled PDF lines to rounded polygons in the source coordinates."""
    contours = []
    for seg in seq:
        if len(seg) == 2:
            points = [seg]
            contours.append(points)
        elif len(seg) == 4:
            points.append(seg[2:])
        else:
            start = points[-1]
            for i in range(1, 17):
                t = i / 16
                u = 1 - t
                points.append(
                    [
                        u**3 * start[j]
                        + 3 * t * u * u * seg[j]
                        + 3 * t * t * u * seg[j + 2]
                        + t**3 * seg[j + 4]
                        for j in range(2)
                    ]
                )
    result = []
    for pts in contours:
        po = pc.PyclipperOffset(2, 5)
        po.AddPath(
            [(round(x * 1000), round(y * 1000)) for x, y in pts],
            pc.JT_ROUND,
            pc.ET_OPENROUND,
        )
        for poly in po.Execute(500 * width):
            q = [[x / 1000, y / 1000] for x, y in poly]
            if not q:
                continue
            result.append(q[0])
            result.extend(a + b for a, b in zip(q, q[1:] + q[:1]))
    return result


def strokes(page, brightness):
    for obj in page.get_drawings():
        color = obj["fill"] if obj["fill"] is not None else obj["color"]
        if not color or sum(color) / len(color) > brightness:
            continue
        seq = []
        for op in obj["items"]:
            if op[0] not in ("l", "c"):
                continue
            if not seq or seq[-1][-2:] != list(op[1]):
                seq.append(list(op[1]))
            seq.append(
                [
                    float(v)
                    for pair in (op[1:] if op[0] == "l" else op[2:])
                    for v in pair
                ]
            )
        if seq and obj["fill"] is None:
            seq = outline_stroke(seq, obj["width"] or 1)
        if seq:
            x0, y0, x1, y1 = bounds(seq)
            if x1 > x0 and y1 > y0:
                yield seq


def sheet(entries, dest, proof=False):
    """Draw labeled stroke or glyph cells, keeping source aspect ratios."""
    doc = fitz.open()
    cols, rows = (9, 12) if proof else (12, 16)
    for i, (label, seq) in enumerate(entries):
        pos = i % (rows * cols)
        if pos == 0:
            page = doc.new_page(width=612, height=792)
            labels = page.new_shape()
            ink = page.new_shape()
        x = 18 + (pos % cols + 0.5) * 576 / cols
        y = 12 + (pos // cols + 0.38) * 768 / rows
        a, b, c, d = bounds(seq)
        size = min(490 / cols / (c - a), 455 / rows / (d - b))
        last = None
        for segment in seq:
            pts = [
                (x + (u - (a + c) / 2) * size, y + (v - (b + d) / 2) * size)
                for u, v in zip(segment[::2], segment[1::2])
            ]
            if len(pts) == 2:
                ink.draw_line(*pts)
            elif len(pts) == 3:
                ink.draw_bezier(last, *pts)
            last = pts[-1]
        ink.finish(width=0, color=None, fill=(0, 0, 0))
        labels.insert_text(
            (x - fitz.get_text_length(label, fontsize=8) / 2, y + 340 / rows),
            label,
            fontsize=8,
        )
        if pos == rows * cols - 1 or i == len(entries) - 1:
            ink.commit()
            labels.commit()
    doc.save(dest, deflate=True)
    doc.close()


def save_json(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def extract(args):
    with fitz.open(args.pdf) as doc:
        if not 1 <= args.page <= len(doc):
            raise ValueError("PDF pages start at 1 and end at " + str(len(doc)))
        page = doc[args.page - 1]
        seqs = list(strokes(page, args.brightness))
        if not seqs:
            raise ValueError(
                "No vector strokes detected. Check the page, export type and brightness limit."
            )
        args.folder.mkdir(parents=True, exist_ok=False)
        save_json(args.folder / "strokes.json", seqs)
        sheet([(str(i), seq) for i, seq in enumerate(seqs)], args.folder / "index.pdf")
        page.get_pixmap(matrix=fitz.Matrix(1.75, 1.75)).save(args.folder / "page.png")
    print(len(seqs), "candidate strokes. Inspect index.pdf alongside page.png.")


def build(args):
    spec = json.loads(args.map.read_text(encoding="utf8"))
    sources = {
        key: json.loads((args.map.parent / path).read_text(encoding="utf8"))
        for key, path in spec["sources"].items()
    }
    pen = float(spec.get("pen", 11.45))
    if not 5 <= pen <= 20:
        raise ValueError("Use a pen width between 5 and 20")
    profile = {}
    cells = []
    for ch, variants in spec["glyphs"].items():
        if len(ch) != 1 or not variants:
            raise ValueError("Expected one character and at least one variant")
        samples = []
        for src, *indices in variants:
            group = sources[src]
            if not indices or any(
                type(i) != int or i < 0 or i >= len(group) for i in indices
            ):
                raise ValueError(f"Invalid stroke IDs for {ch!r} in {src}")
            if len(set(indices)) != len(indices):
                raise ValueError(f"Duplicate stroke in {ch!r}")
            seq = [seg for i in indices for seg in group[i]]
            label = src + "-" + ",".join(map(str, indices))
            samples.append((label, seq))
        cell = spec.get("metrics", {}).get(ch) or metrics(ch)
        profile[ch] = calibrate(ch, samples, cell, pen)
        display = ch if ch.isascii() else f"U+{ord(ch):04X}"
        for i, entry in enumerate(profile[ch]):
            cells.append((f"{display} / {i + 1}", entry[-1]))
    if not cells:
        raise ValueError("Label at least one glyph")
    args.folder.mkdir(parents=True, exist_ok=False)
    sheet(cells, args.folder / "proof.pdf", True)
    save_json(args.folder / "ink.json", profile)
    print(
        len(profile),
        "characters,",
        len(cells),
        "variants. Review proof.pdf before rendering.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    ex = sub.add_parser("extract", help="Index a vector PDF page")
    ex.add_argument("pdf", type=Path)
    ex.add_argument("page", type=int, help="One-based page number")
    ex.add_argument("folder", type=Path, help="New output directory")
    ex.add_argument(
        "--brightness", type=float, default=0.7, help="Maximum mean ink RGB from 0 to 1"
    )
    ex.set_defaults(run=extract)
    bu = sub.add_parser("build", help="Build a normalized profile from a label map")
    bu.add_argument("map", type=Path)
    bu.add_argument("folder", type=Path, help="New output directory")
    bu.set_defaults(run=build)
    args = parser.parse_args()
    try:
        args.run(args)
    except (KeyError, ValueError, OSError) as e:
        parser.error(str(e))
