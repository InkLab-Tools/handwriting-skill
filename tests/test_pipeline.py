"""End-to-end checks. No personal documents or network access are needed."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import fitz
from demo import generate

SCRIPTS = Path(__file__).resolve().parents[1] / "handwriting-from-pdf" / "scripts"


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "demo"
        generate(self.root)

    def cli(self, script, *args, error=None):
        proc = subprocess.run(
            [sys.executable, SCRIPTS / script, *args],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        if error:
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(error, proc.stderr)
        else:
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def write(self, name, obj):
        (self.root / name).write_text(json.dumps(obj), encoding="utf-8")

    def index(self):
        self.cli("profile.py", "extract", "sample.pdf", "1", "indexed")

    def build(self):
        self.index()
        self.cli("profile.py", "build", "labels.json", "profile")

    def render(self, output, **kw):
        self.cli("render.py", "profile/ink.json", "layout.json", output, **kw)

    def pixels(self, name):
        with fitz.open(self.root / name) as doc:
            self.assertEqual(len(doc), 1)
            return doc[0].get_pixmap(colorspace=fitz.csGRAY).samples

    def test_variants_and_reproducibility(self):
        self.build()
        seqs = self.read("indexed/strokes.json")
        self.assertEqual(len(seqs), 14)
        # A vertical stroke must retain its starting point.
        ys = [v for seg in seqs[0] for v in seg[1::2]]
        self.assertGreater(max(ys) - min(ys), 16)
        bank = self.read("profile/ink.json")
        self.assertEqual(len(bank["f"]), 2)
        self.assertEqual(len(bank["i"]), 2)
        self.render("a.pdf")
        self.render("b.pdf")
        a = self.pixels("a.pdf")
        self.assertGreater(sum(x < 128 for x in a), 400)
        self.assertEqual(a, self.pixels("b.pdf"))
        spec = self.read("layout.json")
        spec["seed"] += 1
        self.write("layout.json", spec)
        self.render("c.pdf")
        self.assertNotEqual(a, self.pixels("c.pdf"))
        self.render("a.pdf", error="fresh output")
        self.assertEqual(a, self.pixels("a.pdf"))

    def test_reject_bad_input(self):
        self.cli(
            "profile.py",
            "extract",
            "sample.pdf",
            "0",
            "indexed",
            error="pages start at 1",
        )
        self.build()
        labels = self.read("labels.json")
        labels["glyphs"]["f"] = [["a", -1]]
        self.write("bad.json", labels)
        self.cli("profile.py", "build", "bad.json", "other", error="Invalid stroke IDs")
        self.write("layout.json", {"pages": [[[20, 40, 12, "x"]]]})
        self.render("bad.pdf", error="Missing glyph")
        self.assertFalse((self.root / "bad.pdf").exists())

    def test_curves_and_empty_page(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.draw_circle((50, 50), 10, color=None, fill=(0, 0, 0))
            p.draw_circle((85, 50), 12, width=2)
            doc.new_page()
            doc.save(self.root / "curves.pdf")
        self.cli("profile.py", "extract", "curves.pdf", "1", "curves")
        seqs = self.read("curves/strokes.json")
        self.assertEqual(len(seqs), 2)
        self.assertTrue(any(len(seg) == 6 for seg in seqs[0]))
        self.cli(
            "profile.py",
            "extract",
            "curves.pdf",
            "2",
            "empty",
            error="No vector strokes",
        )

    def test_pdf_clip_and_math(self):
        self.build()
        self.write(
            "layout.json",
            {
                "pages": [
                    [
                        ["clip", "sample.pdf", 1, [0, 0, 270, 105], 50, 20, 270],
                        ["brace", 30, 160, 80],
                        [52, 190, 16, "∑{1}{2} f_i^2 → ¯i"],
                    ]
                ]
            },
        )
        self.render("mixed.pdf")
        with fitz.open(self.root / "mixed.pdf") as doc:
            for region in [fitz.Rect(50, 20, 320, 125), fitz.Rect(50, 145, 250, 245)]:
                data = doc[0].get_pixmap(clip=region, colorspace=fitz.csGRAY).samples
                self.assertGreater(sum(x < 128 for x in data), 100)


if __name__ == "__main__":
    unittest.main()
