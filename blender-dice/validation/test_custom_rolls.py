"""Small plan tests. Blender and a camera are not needed."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
from render_custom_rolls import parse_dice, configuration, plan, SIDES, tint, wait_for_render


class CustomRollTests(unittest.TestCase):
    def test_default(self):
        args=configuration(["--plan"])
        self.assertEqual(args.sides,SIDES)
        self.assertEqual([x["sides"] for x in plan(args)[0]["dice"]],list(SIDES))

    def test_counts_and_printed_zero(self):
        terms="2D4=3 + d10=0 d10=10+2d6"
        self.assertEqual(parse_dice(terms),[(4,3),(4,3),(10,10),(10,10),(6,None),(6,None)])
        a=configuration(["--plan","--dice",terms,"--styles","night"])
        for d in plan(a)[0]["dice"][2:4]:
            self.assertEqual((d["text"],d["value"],d["style"]),("0",10,"night"))

    def test_bad_requests(self):
        for bad in [""," ","d3","d100","0d6","d6=0","d10=11","d4=7","d8=9","d20=01",
                    "-1d6","d20+","d4++d8","2d6+12d4","13d8","2d8+3","d8=2=3","d6x3"]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                parse_dice(bad)

    def test_limits(self):
        with tempfile.TemporaryDirectory() as existing:
            for argv in ([],["--out",existing],["--plan","--tilt","nan"],["--plan","--tilt","13"],
                         ["--plan","--repeat","0"],["--plan","--repeat","1001"],["--plan","--samples","0"],
                         ["--plan","--styles","shell,shell"],["--plan","--styles",",citron"],["--plan","--read"]):
                with self.subTest(argv=argv),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                    configuration(argv)
            self.assertEqual(list(Path(existing).iterdir()),[])

    def test_fixed_values_and_order(self):
        args=configuration(["--plan","--dice","d8=7+2d4=2","--dice","12d10=0","--repeat","9"])
        self.assertEqual([r["total"] for r in plan(args)],[11,120]*9)

    def test_resizing_and_changing_styles_preserve_values(self):
        base=["--plan","--seed","123","--repeat","8","--dice","2d20+3d8+d4=3+6d10"]
        a=plan(configuration(base))
        self.assertEqual(a,plan(configuration(base)))
        for options in (["--resolution","3840x2160"],["--light","window","--tilt","12"],
                        ["--styles","shell"],["--layout","reflected"]):
            b=plan(configuration(base+options))
            scores=lambda rows:[[d["value"] for d in r["dice"]] for r in rows]
            self.assertEqual(scores(a),scores(b))
        self.assertNotEqual(a[0]["dice"],a[-1]["dice"])

    def test_all_scores(self):
        for side in SIDES:
            for value in range(1,side+1):
                raw=f"d{side}={value}"
                self.assertEqual(parse_dice(raw),[(side,value)])

    def test_material_control(self):
        base = ["--plan","--styles","brass,aqua,patina"]
        self.assertEqual(tint("d7d3cb","34323b",0),"d7d3cb")
        self.assertEqual(tint("d7d3cb","34323b",1),"34323b")
        self.assertEqual(plan(configuration(base)),plan(configuration(base+["--patina-contrast",".5"])))
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            configuration(["--plan","--patina-contrast","0"])

    def test_exit_watch_does_not_interrupt_rendering(self):
        slow = subprocess.TimeoutExpired("mock",5)
        with tempfile.TemporaryDirectory() as f:
            child = Mock()
            child.wait.side_effect = [slow,slow,0]
            wait_for_render(child,Path(f),grace=0)
            child.terminate.assert_not_called()
            child.wait.side_effect = [1]
            with self.assertRaises(subprocess.CalledProcessError):
                wait_for_render(child,Path(f))

    def test_exit_watch_after_complete_manifest(self):
        with tempfile.TemporaryDirectory() as f:
            (Path(f)/"settings.json").write_text(json.dumps(dict(group="custom",frames=3,trays=2)))
            slow = subprocess.TimeoutExpired("mock",5)
            child = Mock()
            child.wait.side_effect = [slow,slow,0]
            with contextlib.redirect_stderr(io.StringIO()):
                wait_for_render(child,Path(f),grace=0)
            child.terminate.assert_called_once()


if __name__=="__main__":
    unittest.main()
