"""Check the training plans without loading local photos or models."""
import json
from pathlib import Path
import unittest

from run_baseline_pipeline import stages
from run_training import commands


class TrainingPlans(unittest.TestCase):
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
