"""No reader calls. Run with -B, or pass --preview for a clearly labeled development fixture."""
import copy
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

import build_roll_gallery as gallery


def fixture(scene, issue="exact"):
    """Invent outcomes to exercise the presentation. Never label them as real runs."""
    dice = []
    for die in scene["dice"]:
        x, y, w, h = die["mark_xywh"]
        dice.append(dict(die_xywh=[int(v) for v in die["die_xywh"]], accepted=True,
                         reason="", dice_type=die["dice_type"], value=die["value"],
                         text=die["text"], mark_center=[int(x+w/2), int(y+h/2)]))
    if dice:
        if issue == "miss":
            dice.pop()
        elif issue == "type":
            alt = next((d for d in dice if d["dice_type"] != "d20"), None)
            if alt:
                alt.update(dice_type="d20", text=str(alt["value"]))
        elif issue == "held":
            dice[0].update(accepted=False, dice_type=None, text=None, value=None, reason="Unclear numeral")
        elif issue == "value":
            v = 1 if dice[0]["value"] != 1 else 2
            dice[0].update(value=v, text=str(v))
    if issue == "extra":
        dice.append(dict(die_xywh=[8, 9, 68, 65], mark_center=None, accepted=False,
                         dice_type=None, value=None, text=None, reason="Check shape and value"))
    expected = max(1, len(scene["dice"]))
    released = len(dice) == expected and all(d["accepted"] for d in dice)
    total = sum(d["value"] for d in dice) if released else None
    status = f"Total {total}" if released else next((d["reason"] for d in dice if d["reason"]),
                                                    f"Found {len(dice)} of {expected} expected")
    return dict(schema=1, mode="mixed", fixture=True, expected=expected, total=total,
                width=scene["width"], height=scene["height"], status=status, dice=dice)


class GalleryTests(unittest.TestCase):
    def setUp(self):
        self.scene = dict(width=480, height=320, dice=[
            dict(dice_type="d10", style="stone", value=10, text="0",
                 die_xywh=[150, 40, 99, 107], mark_xywh=[190, 82, 20, 29]),
            dict(dice_type="d10", style="jade", value=2, text="2",
                 die_xywh=[300, 110, 107, 120], mark_xywh=[334, 131, 25, 29])])

    def compare(self, first, second):
        return gallery.compare(self.scene, {"before": first, "after": second})

    def test_order_and_correct_sum_wrong_die(self):
        old, new = fixture(self.scene, "type"), fixture(self.scene)
        new["dice"].reverse()
        r = self.compare(old, new)
        self.assertEqual(r["score"], r["before"]["total"])
        self.assertEqual((r["before"]["state"], r["after"]["state"]), ("wrong", "exact"))
        self.assertEqual(r["items"][0]["after"]["value"], 10)
        self.assertEqual(r["items"][0]["before"]["state"], "type")

    def test_never_publish_unconfirmed_values(self):
        old, new = fixture(self.scene, "miss"), fixture(self.scene, "held")
        r = self.compare(old, new)
        self.assertNotIn("before", r["items"][1])
        self.assertEqual(r["items"][1]["actual"]["type"], "d10")
        self.assertIsNone(r["items"][0]["after"]["value"])
        new["dice"][0]["value"] = 10
        with self.assertRaises(ValueError):
            self.compare(old, new)

    def test_duplicate_box_and_extras(self):
        duplicate = fixture(self.scene)
        duplicate["dice"][1]["die_xywh"] = duplicate["dice"][0]["die_xywh"]
        r = self.compare(duplicate, fixture(self.scene, "extra"))
        self.assertEqual([r[k]["state"] for k in ("before", "after")], ["wrong", "held"])
        self.assertEqual(len(r["items"]), 4)
        self.assertNotIn("before", r["items"][1])
        self.assertNotIn("actual", r["items"][2])

    def test_empty_controls(self):
        release = fixture(self.scene)
        release.update(expected=1, total=10, dice=release["dice"][:1])
        self.scene["dice"] = []
        r = self.compare(release, fixture(self.scene))
        self.assertEqual(r["before"]["state"], "false_total")
        self.assertEqual(r["after"]["state"], "empty")
        self.assertEqual(r["items"][0]["before"]["state"], "extra")

    def test_shapes(self):
        x = fixture(self.scene)
        for bad_box in [[1, 2, -1, 4], [1, 2, 30, float("nan")], []]:
            y = copy.deepcopy(x)
            y["dice"][0]["die_xywh"] = bad_box
            with self.assertRaises(ValueError):
                self.compare(x, y)

    def test_four_studies_and_twelve_positions(self):
        # Use only mock files, even when the deployed studies are present.
        with TemporaryDirectory(prefix="gallery-four-fixture-") as temp:
            root = Path(temp)
            page = root / "fixture.html"
            groups = {}
            for name in gallery.DEFAULTS:
                source = root / "fixture" / name
                source.mkdir(parents=True)
                groups[name] = source
                for version in gallery.VERSIONS:
                    (root / version / name).mkdir(parents=True)
                rows = []
                for count in ([6, 12] if name == "dozen" else [6]):
                    scene = dict(source="synthetic", file=f"roll{count}.png", empty_file="empty.png",
                                 rig="fixture", width=960, height=640, dice=[])
                    for i in range(count):
                        x, y = 50 + i % 4 * 225, 50 + i // 4 * 200
                        scene["dice"].append(dict(dice_type="d20", style="mock", value=i+1, text=str(i+1),
                                                  die_xywh=[x, y, 100, 100], mark_xywh=[x+40, y+40, 20, 20]))
                    rows.append(json.dumps(scene))
                    for image in (scene["file"], scene["empty_file"]):
                        (source / image).write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 960, 640))
                    for version in gallery.VERSIONS:
                        raw = fixture(scene, "miss" if version == "before" else "exact")
                        (root / version / name / f"roll{count}.json").write_text(json.dumps(raw), encoding="utf8")
                (source / "scenes.jsonl").write_text("\n".join(rows), encoding="utf8")
            groups = {g["id"]: g for g in gallery.build(root, groups, page, fixture=True)}
            self.assertEqual(set(groups), {"blind", "clean", "blindcam", "dozen"})
            self.assertEqual(groups["blind"]["paired"], "blindcam")
            self.assertEqual(groups["blindcam"]["paired"], "blind")
            self.assertNotIn("paired", groups["dozen"])
            last = groups["dozen"]["rolls"][-1]
            self.assertEqual([last["count"], last["score"]], [12, 78])
            self.assertNotIn("before", last["items"][11])
            self.assertEqual(last["items"][11]["after"]["value"], 12)

    def test_custom_folder_and_integrity_checks(self):
        with TemporaryDirectory(prefix="gallery-test-") as temp:
            root = Path(temp)
            source = root / "development example"
            source.mkdir()
            page = root / "fixture.html"
            scene = dict(self.scene, source="synthetic", file="one.png", empty_file="blank.png", rig="test")
            scene["dice"][0]["style"] = "a</script><script>b"
            manifest = source / "scenes.jsonl"
            manifest.write_text(json.dumps(scene), encoding="utf8")
            # The page builder needs only the PNG signature and IHDR dimensions.
            images = {}
            for file in ("one.png", "blank.png"):
                path = source / file
                path.write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 480, 320))
                images[file] = gallery.digest(path)
            for version in ("before", "after"):
                dest = root / version / "dev"
                dest.mkdir(parents=True)
                (dest / "one.json").write_text(json.dumps(fixture(scene)), encoding="utf8")
                record = dict(manifest=gallery.digest(manifest), images=images, archive=version)
                (dest.parent / "dev.json").write_text(json.dumps(record), encoding="utf8")
            args = root, {"dev": source}, page
            with self.assertRaisesRegex(ValueError, "fixture marker"):
                gallery.build(*args)
            gallery.build(*args, fixture=True)
            html = page.read_text(encoding="utf8")
            self.assertIn("development%20example/one.png", html)
            self.assertNotIn(scene["dice"][0]["style"], html)
            self.assertNotIn("/*DATA*/{}", html)
            (source / "blank.png").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Source image changed"):
                gallery.build(*args, fixture=True)
            self.assertEqual(page.read_text(encoding="utf8"), html)


def preview():
    # Only development folders. The invented per-file JSONs are temporary.
    groups = {"new": gallery.RENDER / "studio-dev", "cam": gallery.RENDER / "studio-dev-camera"}
    output = gallery.RENDER / "studio-preview.html"
    states = ["exact", "held", "miss", "exact", "extra", "type", "value", "exact"]
    with TemporaryDirectory(dir=gallery.RENDER, prefix="gallery-fixture-") as temp:
        folder = Path(temp)
        for name, src in groups.items():
            for version in ("before", "after"):
                target = folder / version / name
                target.mkdir(parents=True)
                rows = (src / "scenes.jsonl").read_text(encoding="utf8").splitlines()
                for i, line in enumerate(rows):
                    scene = json.loads(line)
                    assert scene["split"] == "dev"
                    issue = states[(i + (version == "after") + 2*(name == "cam")) % len(states)]
                    path = target / (gallery.key(scene) + ".json")
                    path.write_text(json.dumps(fixture(scene, issue)), encoding="utf8")
        gallery.build(folder, groups, output, fixture=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--preview"]:
        preview()
    else:
        unittest.main()
