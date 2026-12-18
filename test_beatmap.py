import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from beatmap import convert, identifier

FONT = os.environ.get("TEST_FONT", "C:/Windows/Fonts/arial.ttf")


def read_chars(path):
    return {
        chr(int(row["id"])): {key: int(value) for key, value in row.items()}
        for row in (
            dict(re.findall(r"(\w+)=(-?\d+)", line))
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("char ")
        )
    }


class ConvertTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def test_metrics_and_atlas(self):
        line, size = convert(FONT, self.out, "t", "0123456789: ", 90)
        chars = read_chars(self.out / "t.fnt")
        self.assertEqual(len(chars), 12)
        self.assertIn(line, (89, 90))
        self.assertEqual(len({chars[d]["xadvance"] for d in "0123456789"}), 1)
        self.assertEqual(chars[" "]["width"], 0)
        self.assertGreater(chars[" "]["xadvance"], 0)

        taken = set()
        for char in chars.values():
            self.assertLessEqual(char["x"] + char["width"], size[0])
            self.assertLessEqual(char["y"] + char["height"], size[1])
            self.assertGreaterEqual(char["yoffset"], 0)
            self.assertLessEqual(char["yoffset"] + char["height"], line)
            pixels = {
                (x, y)
                for x in range(char["x"], char["x"] + char["width"])
                for y in range(char["y"], char["y"] + char["height"])
            }
            self.assertFalse(taken & pixels)
            taken |= pixels

        font = ET.parse(self.out / "t.xml").getroot().find("font")
        self.assertEqual(font.get("antialias"), "true")

    def test_old_style_figures_fit_the_height(self):
        line, _ = convert("C:/Windows/Fonts/georgia.ttf", self.out, "g", "0123456789", 90)
        self.assertIn(line, (89, 90))

    def test_mono_has_only_black_and_white(self):
        convert(FONT, self.out, "m", "0123456789:", 40, mono=True)
        with Image.open(self.out / "m.png") as sheet:
            self.assertEqual({value for _, value in sheet.getcolors()}, {0, 255})
        self.assertNotIn("antialias", (self.out / "m.xml").read_text(encoding="utf-8"))

    def test_missing_glyph_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "字"):
            convert(FONT, self.out, "x", "0字", 40)

    def test_identifier(self):
        self.assertEqual(identifier("Roboto-Bold 90"), "Roboto_Bold_90")
        self.assertEqual(identifier("7seg"), "_7seg")


if __name__ == "__main__":
    unittest.main()
