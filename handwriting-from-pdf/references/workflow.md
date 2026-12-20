# Formats and troubleshooting

## Candidate sheets and labels

Each extract command writes page.png, index.pdf and strokes.json into a fresh directory. Pass --brightness 0.85 to include lighter paths if needed. The default maximum mean RGB is 0.7. Re-indexing with different settings can change the IDs. Each candidate is one PDF drawing path. Some exporters combine strokes into whole words or layers. The tool cannot split such paths into letters.

The following labels match only the synthetic demo in this repository.

~~~json
{
  "sources": {"a": "indexed/strokes.json"},
  "glyphs": {
    "i": [["a", 0, 1], ["a", 4, 5]],
    "f": [["a", 2, 3], ["a", 6, 7]]
  },
  "pen": 11.45,
  "metrics": {"f": [59, 137, 40]}
}
~~~

Paths are relative to labels.json. Each variant starts with a source key followed by the IDs of all parts of **one** character from that page. To add another page, add its strokes.json to sources under a different key and use that key for the new variants. Labels are single Unicode characters. When changing a mapping, rebuild the profile.

- Each segment is a move [x,y], a line [x0,y0,x1,y1], or a cubic [cx1,cy1,cx2,cy2,x,y]. Positions are in PDF page points, measured from the top left.
- Optional metrics are [width, height, descent] with capital height 100. Positive descent extends below the baseline. Supply metrics for symbols without presets. Latin letters, digits and common operators have presets.
- Optional pen is the approximate stroke width in those units, from 5 to 20. The builder measures stroke width along the skeleton, applies bounded contour offsets and preserves some width variation. If small counters close, reduce pen or choose a clearer sample.
- ink.json stores a list of [width, height, descent, source tag, outline] variants for each character. Keep it private. The script needs only this file for later rendering.

## Layout

~~~json
{
  "paper": [612, 792],
  "seed": 42,
  "vary_letters": true,
  "pages": [
    [[32, 52, 14, "if    if    if"], [32, 100, 14, "f_i    f^i", 300, "center"]]
  ]
}
~~~

All positions are in points (72 per inch), measured right and down from the top left. Each page is a list of items.

| Item | Meaning |
| --- | --- |
| [x, baseline, size, text] | One line. Size is approximate capital height. |
| [x, baseline, size, text, width, "center"] | Center within width. Omit "center" for left alignment. |
| ["brace", x, y, height] | A left brace starting at its top. |
| ["clip", "figure.pdf", 1, [20,30,300,170], 45,160,280] | Copy part of page 1 at x=45 and y=160 with width 280. Paths resolve relative to layout.json. |

Use only trusted layout files and verify clip paths before rendering. A clip is a viewing window, **not redaction**. Use a separate, sanitized figure file when sharing. Text is rendered as outlines and is not searchable. The renderer does not wrap paragraphs. It compresses long lines horizontally. Split lines when it reports Tight line.

## Math syntax

| Input | Result |
| --- | --- |
| f_i, f^{12}, f_i^2 | Subscript, superscript, or aligned indices |
| ÷{1}{2} | Stacked fraction |
| ∑{i=1}{n} | Sum with limits |
| ¯Q, ˆS | Overbar and hat |
| →, ⇒, · | Drawn arrows and dot |

This is a small layout syntax. Convert LaTeX expressions manually. Ordinary characters inside expressions also need glyphs. Use braces for multi-character groups. Allow extra vertical space above and below fractions and sums. A missing glyph stops rendering.

With vary_letters enabled, the renderer cycles through available alphanumeric samples and slightly bends each outline. Disabling it turns off outline warping and cycling. Small placement variations remain. The same profile, layout, seed and environment reproduce the same visual result.

## Page review

Run from the private directory, using the same Python environment and a fresh preview folder.

~~~python
from pathlib import Path
import fitz

folder = Path("preview")
folder.mkdir()
with fitz.open("result.pdf") as doc:
    for i, page in enumerate(doc, 1):
        page.get_pixmap(matrix=fitz.Matrix(2, 2)).save(folder / f"{i}.png")
~~~

Look at words like "if" and repeated digits at full size. Confirm dots and bars are present and compare subscripts, signs, tables and page breaks against the original. Use new filenames for revisions.
