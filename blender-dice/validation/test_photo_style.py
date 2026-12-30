"""Exercise both photo entry points without a camera, private images or Blender."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
import fit_photo
import photo_style


class PhotoStyleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "style.json"
        image = Image.new("RGB", (100, 100), "#edc021")
        ImageDraw.Draw(image).rectangle((47, 32, 53, 68), fill="#ddffff")
        self.frame = self.root / "frame.png"
        image.save(self.frame)
        self.label = dict(synthetic=False, dice=[dict(dice_type="d10", readable=True, text="1",
                          die_xywh=[0, 0, 100, 100], mark_xywh=[40, 30, 20, 40])])

    def fit(self, *args):
        (self.root / "annotation.json").write_text(json.dumps(self.label))
        with patch.object(sys, "argv", ["fit_photo.py", "--out", str(self.out), *map(str, args)]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            fit_photo.main()

    def test_small_and_large_marks_have_the_same_scale(self):
        small = fit_photo.shape(Image.new("L", (4, 12), 255))
        large = fit_photo.shape(Image.new("L", (40, 120), 255))
        self.assertTrue((small == large).all())

    def test_reject_synthetic_and_d4_groups(self):
        for synthetic in [True, False]:
            self.label["synthetic"] = synthetic
            self.label["dice"][0]["dice_type"] = "d6" if synthetic else "d4"
            with self.assertRaises(SystemExit):
                self.fit("--capture", self.root, 1)
            self.assertFalse(self.out.exists())

    def test_reject_misplaced_numeral(self):
        with self.assertRaisesRegex(ValueError, "inside the body"):
            self.fit("--photo", self.frame, 1, 0, 0, 60, 60, 40, 30, 20, 40)

    @unittest.skipUnless(Path("C:/Windows/Fonts/arial.ttf").is_file(), "requires Windows fonts")
    def test_matching_inputs_and_overrides(self):
        options = ["--ink-sample", "ddffff", "--pigment", "003cad", "--depth", ".04"]
        self.fit("--capture", self.root, 1, *options)
        style = photo_style.load_style(self.out)
        self.assertEqual(style["primary"], "edc021")
        self.assertEqual(style["pigment"], "003cad")
        self.assertEqual(style["depth"], .04)
        with self.assertRaises(FileExistsError):
            self.fit("--capture", self.root, 1, *options)
        self.out = self.root / "from-boxes.json"
        self.fit("--photo", self.frame, 1, 0, 0, 100, 100, 40, 30, 20, 40, *options)
        self.assertEqual(style, photo_style.load_style(self.out))
        for invalid in [dict(font="../arial.ttf"), dict(depth=.9), dict(primary="red"), dict(pattern="fake")]:
            with self.assertRaises(ValueError):
                photo_style.validate_style(style | invalid)


if __name__ == "__main__":
    unittest.main()
