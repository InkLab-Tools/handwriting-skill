"""Generate a tiny artificial handwriting exercise. All paths are synthetic."""

import json
import sys
from pathlib import Path

import fitz


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    doc = fitz.open()
    p = doc.new_page(width=270, height=105)

    def stroke(pts, pen=2):
        shape = p.new_shape()
        shape.draw_polyline(pts)
        shape.finish(width=pen, lineCap=1, lineJoin=1, closePath=False)
        shape.commit()

    stroke([(20, 46), (21, 63)])
    stroke([(20, 37), (20.3, 38)], 3)
    stroke([(34, 73), (36, 39), (39, 34), (45, 33), (46, 37)])
    stroke([(30, 48), (44, 47)])
    stroke([(65, 45), (64, 62)], 2.6)
    stroke([(64, 36), (65, 37)], 2.6)
    stroke([(78, 74), (79, 57), (79, 39), (83, 34), (88, 35)], 2.5)
    stroke([(74, 48), (87, 49)], 2.5)
    stroke([(137, 38), (140, 35), (141, 62)])
    stroke([(161, 36), (168, 35), (173, 38), (172, 44), (160, 61), (174, 60)])
    stroke([(193, 45), (208, 45)])
    stroke([(200, 38), (200, 53)])
    stroke([(230, 43), (247, 43)])
    stroke([(230, 50), (247, 50)])
    doc.save(folder / "sample.pdf")
    doc.close()
    labels = {
        "sources": {"a": "indexed/strokes.json"},
        "glyphs": {
            "i": [["a", 0, 1], ["a", 4, 5]],
            "f": [["a", 2, 3], ["a", 6, 7]],
            "1": [["a", 8]],
            "2": [["a", 9]],
            "+": [["a", 10, 11]],
            "=": [["a", 12, 13]],
        },
    }
    layout = {
        "paper": [310, 166],
        "seed": 18,
        "pages": [
            [
                [25, 37, 16, "if    if    if    if"],
                [25, 80, 15, "1 + 1 = 2     f_1 + f_2"],
                [25, 132, 15, "÷{1}{2} + ÷{1}{2} = 1"],
            ]
        ],
    }
    for name, data in [("labels", labels), ("layout", layout)]:
        (folder / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
