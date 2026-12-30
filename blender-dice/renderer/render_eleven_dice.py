"""Twelve independent 11-die developer demonstration scenes plus their empty tray."""
import argparse
from collections import Counter
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_dataset as studio


class Eleven(studio.Session):
    def trays(self, scenes, rig):
        # Reuse Studio's complete-set recipe with demo materials and new seeds.
        # Rotate which duplicate is omitted. Each type occurs 22 times.
        args = self.args
        rng = random.Random(f"eleven:{args.seed}")
        light = studio.illuminate(self.scene, self.lights, rng, "diffuse")
        view = studio.camera(self.scene, self.cam, (1440, 960), (0, 0, .97), .06, 47., 19.5, .75, .21)
        empty = self.shot(scenes, "empty", rig, [], view, rng, light, .62, "empty")
        self.inventory.group = "dozen"
        coverage = studio.Coverage(args.seed, "eleven")
        counts = Counter()
        results = set()
        for i in range(args.trays):
            full, kind = self.inventory.roll(2*i+1, rng, False)
            del full[6 + i % 6]
            roll = [(asset, coverage.next_result(asset.spec.sides)) for asset, _ in full]
            counts.update(asset.spec.sides for asset, _ in roll)
            results.update((asset.spec.sides, value) for asset, value in roll)
            dice = studio.scatter(roll, view, rng, centered=(i%5 in (0, 2)), min_gap=14.)
            if len(dice) != 11 or len({d.asset.spec.sides for d in dice}) != 6:
                raise ValueError("Invalid 11-die roll")
            self.shot(scenes, f"roll_{i:03d}", rig, dice, view, rng, light, .62,
                      "two_finishes" if kind == "two_sets" else kind, empty)
        if set(counts.values()) != {22} or len(results) != 60:
            raise ValueError("Incorrect value coverage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=631732)
    parser.add_argument("--cpu", action="store_true")
    parser.set_defaults(group="eleven", raw=False, samples=24, styles=("shell", "lagoon"),
                        rigs=("flannel",), layout="standard", trays=12, poses=0,
                        large=False, extra=0, extra_d4=0, quick=False, all_types=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    studio.SPLITS["eleven"] = "demo"
    Eleven(args).run()

