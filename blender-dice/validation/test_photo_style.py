"""Exercise both photo entry points without a camera, private images or Blender."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
import face_finish
import face_material
import fit_photo
from capture_policy import fingerprint,validate_sources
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
        if "--capture" in args:
            folder=self.root/"captures/session/one"
            folder.mkdir(parents=True,exist_ok=True)
            (folder/"frame.png").write_bytes(self.frame.read_bytes())
            (folder/"prediction.json").write_text(json.dumps(dict(session="session",roll_id="r",frame_id="one",
                    synthetic=self.label["synthetic"],camera="fixture",time="/Date(123)/")))
            (folder/"annotation.json").write_text(json.dumps(self.label))
            (self.root/"splits.json").write_text('{"reserved_sessions":[],"reserved_sets":[]}')
            job=fingerprint(folder)[:20]
            approval=self.root/"review"/job
            approval.mkdir(parents=True,exist_ok=True)
            d=self.label["dice"][0]
            labels=dict(set="amber",dice=[dict(type=d["dice_type"],die_id="a",text=d["text"],
                        box=d["die_xywh"],mark=d["mark_xywh"])])
            (approval/"approved.json").write_text(json.dumps(dict(id=job,labels=labels,annotation=dict(human_approved=True))))
            args=("--capture",folder,*args[2:])
        with patch.object(fit_photo,"DATA",self.root), patch.object(sys, "argv", ["fit_photo.py", "--out", str(self.out), *map(str, args)]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            fit_photo.main()

    def test_color_map_preserves_direction_and_excludes_print(self):
        image = Image.new("RGB", (100, 100), "#edc021")
        draw = ImageDraw.Draw(image)
        draw.rectangle((60, 0, 99, 99), fill="#b72c15")
        draw.rectangle((35, 20, 55, 80), fill="#222120")
        draw.rectangle((40, 25, 51, 75), fill="#3691ec")
        style = dict(primary="edc021", secondary="b72c15")
        corners = [[0, 0], [99, 0], [99, 99], [0, 99]]
        colors = np.asarray(face_finish.measure_resin(image, corners, style, 1))
        self.assertGreater(colors[5, 0, 1], colors[5, -1, 1] + 100)
        self.assertLess(colors[..., 2].max(), 40)
        self.assertGreater(colors[..., 0].min(), 150)
        rotated = np.asarray(face_finish.measure_resin(image, corners[1:] + corners[:1], style, 1))
        np.testing.assert_array_equal(rotated, np.rot90(colors))
        for wrong in (corners[::-1], corners[:3], corners[:3]+[[0, 125]]):
            with self.assertRaises(ValueError):
                face_finish.face_points(wrong, 10, 100, 100)

    def test_trim_is_clipped_and_rounded(self):
        mask = np.zeros((100, 100))
        face_material.stroke(mask, [0, .1], [.4, .1], .03)
        self.assertEqual(mask[10, 0], 1)
        self.assertEqual(mask[10, 41], 1)
        self.assertFalse(mask[14:, :].any())
        self.assertFalse(mask[:, 44:].any())

    def test_amber_guide_and_line_validation(self):
        root = Path(__file__).resolve().parents[2]
        guide = json.loads((root/"skills/match-dice/examples/amber.json").read_text())
        self.assertEqual(set(guide["faces"]), set("123456"))
        for face in guide["faces"].values():
            face["colors"] = np.zeros((11, 11, 3))
            face_finish.face_points(face["corners"], 8, 842, 826)
        face_finish.validate_faces(guide)
        guide["faces"]["5"]["lines"].append([0, 0, 105, 10])
        with self.assertRaises(ValueError):
            face_finish.validate_faces(guide)

    def test_small_and_large_marks_have_the_same_scale(self):
        small = fit_photo.shape(Image.new("L", (4, 12), 255))
        large = fit_photo.shape(Image.new("L", (40, 120), 255))
        self.assertTrue((small == large).all())

    def test_reject_synthetic_and_d4_groups(self):
        for synthetic in [True, False]:
            self.label["synthetic"] = synthetic
            self.label["dice"][0]["dice_type"] = "d6" if synthetic else "d4"
            with self.assertRaises(ValueError):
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
        validate_sources(style,self.root)
        (self.root/"splits.json").write_text('{"reserved_sessions":[],"reserved_sets":["amber"]}')
        with self.assertRaisesRegex(ValueError,"reserved"):
            validate_sources(style,self.root)
        self.assertEqual(style.pop("capture_sources")[0]["die_id"],"a")
        self.assertEqual(style, photo_style.load_style(self.out))
        for invalid in [dict(font="../arial.ttf"), dict(depth=.9), dict(primary="red"), dict(pattern="fake"), dict(outline=.25)]:
            with self.assertRaises(ValueError):
                photo_style.validate_style(style | invalid)


if __name__ == "__main__":
    unittest.main()
