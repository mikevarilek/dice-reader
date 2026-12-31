"""Check the training plans without loading local photos or models."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from dice_network import Model
from poly_data import Dice
import unittest

from run_baseline_pipeline import stages
from run_training import commands


class TrainingPlans(unittest.TestCase):
    def test_loaded_weights_must_be_complete(self):
        model=Model("token",np.random.default_rng(1))
        with TemporaryDirectory() as temp:
            path=Path(temp)/"m.npz"
            model.save(path)
            other=Model("token",np.random.default_rng(2))
            self.assertNotEqual(model.onnx_bytes(),other.onnx_bytes())
            other.load(path)
            self.assertEqual(model.onnx_bytes(),other.onnx_bytes())
            params=model.state()
            params.pop("l0_w")
            np.savez(path,**params)
            with self.assertRaisesRegex(ValueError,"Incomplete"):
                other.load(path)

    def test_weighted_and_control_share_class_mix_and_augments(self):
        data=Dice.__new__(Dice)
        data.robust=False
        data.groups=[np.arange(0,3),np.arange(3,6)]
        data.token_groups=data.groups
        for token in [True,False]:
            samples=[]
            for weights in (None,np.array([1,1,4,4,1,1])):
                data.priority=weights
                rng=np.random.default_rng(17)
                indices=data.sample(rng,4096,token,np.random.default_rng(75))
                samples.append((indices,rng.normal(size=48)))
            (a,first),(b,second)=samples
            np.testing.assert_array_equal(first,second)
            np.testing.assert_array_equal(a//3,b//3)
            self.assertGreater((b==2).sum(),(a==2).sum())

    def test_production_dependencies(self):
        built = set()
        for name, command in commands().items():
            parts = command.split()
            if "--start" in parts:
                start = Path(parts[parts.index("--start") + 1])
                if start.parent.name == "poly":
                    self.assertEqual(start.as_posix(), "out/checkpoints/poly/mark3.npz")
                else:
                    self.assertIn(start.stem, built, name)
            if name.endswith("-all"):
                for flag in ("--shape", "--token"):
                    self.assertIn(Path(parts[parts.index(flag) + 1]).name, built)
            built.add(name)
        selection = json.loads(Path(__file__).with_name("studio_weights.json").read_text())
        self.assertTrue({Path(stem).name for stem in selection.values()} <= built)

    def test_distinct_training_populations(self):
        production = commands()
        evaluation = commands("evaluation")
        experiments = commands("experiments")
        self.assertEqual(set(experiments), {f"guard{i}" for i in range(2, 8)})
        self.assertFalse(production.keys() & (evaluation.keys() | experiments.keys()))
        for kind in ("shape", "token"):
            self.assertIn("--scope deployment", production[kind + "-all"])
            self.assertIn("--scope held-out", evaluation[kind + "-folds"])
            self.assertNotIn("--photos", evaluation[kind + "-control"])
        self.assertIn("studio/shape4.npz", production["guard8"])
        self.assertIn("studio/guard8.npz", production["guard9"])

    def test_render_and_pack_paths_agree(self):
        baseline = dict(stages())
        for key in ("train", "variants", "variants2", "cal", "dev", "cal-dev"):
            render = baseline["render-" + key]
            source = render[render.index("--out") + 1]
            self.assertEqual("/datasets/" in source, not key.endswith("dev"))
            pack = baseline["pack-" + key]
            self.assertIn(source, pack)
            self.assertIn("out/cache/poly/" + key, pack)
        self.assertIn("../render-review/datasets/poly-negatives/train", baseline["pack-recorded"])


if __name__ == "__main__":
    unittest.main()
