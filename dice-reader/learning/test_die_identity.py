"""Exercise ID suggestions with generated crops and no personal images."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from die_identity import suggest_identities


class IdentityTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cards = []

    def card(self, status="ready", set_id="", die_id="draft", typ="d6",
             body="#115e74", ink="white", pattern=False, rotation=0, print_text="1", copies=1):
        crop = Image.new("RGB", (100, 100), body)
        brush = ImageDraw.Draw(crop)
        if pattern:
            for x in range(0, 100, 12):
                brush.rectangle((x, 0, x+3, 99), fill="#e1a520")
        if print_text == "1":
            brush.rectangle((46, 30, 53, 69), fill=ink)
        else:
            brush.rectangle((33, 33, 66, 66), outline=ink, width=5)
        path = self.root/f"{len(self.cards)}.png"
        frame = Image.new("RGB", (100*copies, 100), "black")
        dice = []
        for i in range(copies):
            frame.paste(crop.rotate(rotation), (100*i, 0))
            dice.append(dict(die_id=die_id, type=typ, text=print_text,
                             box=[100*i, 0, 100, 100], mark=[100*i+30, 30, 40, 40]))
        frame.save(path)
        card = dict(status=status, image=path.name, labels=dict(set=set_id, dice=dice, no_die=[]))
        self.cards.append(card)
        return card

    def suggestions(self, card):
        labels = [deepcopy(c["labels"]) for c in self.cards]
        suggest_identities(self.root, self.cards)
        self.assertEqual(labels, [c["labels"] for c in self.cards])
        return card["identity_suggestions"]

    def test_multiple_views_of_one_object_and_rotation(self):
        query = self.card(body="#186782", rotation=90)
        ref = self.card("approved", "ocean", "a")
        self.card("approved", "ocean", "a", rotation=180)
        self.card("approved", "ocean", "b", body="#a82b53")
        match, = self.suggestions(query)
        self.assertEqual((match["set"], match["die_id"]), ("ocean", "a"))
        self.assertIn("numeral shape", match["reason"])
        self.assertNotIn("identity_suggestions", ref)

    def test_distinct_print_can_share_resin_and_ink(self):
        self.card("approved", "ocean", "a")
        query = self.card(print_text="6")
        match, = self.suggestions(query)
        self.assertEqual(match["die_id"], "a")
        self.assertNotIn("numeral shape", match["reason"])

    def test_similar_identity_or_conflicting_set_withholds(self):
        self.card("approved", "ocean", "a")
        self.card("approved", "ocean", "b", body="#145e77")
        self.assertEqual(self.suggestions(self.card()), [None])
        self.assertEqual(self.suggestions(self.card(set_id="elsewhere")), [None])

    def test_one_physical_object_cannot_match_both_dice(self):
        self.card("approved", "ocean", "a")
        self.assertEqual(self.suggestions(self.card(copies=2)), [None, None])

    def test_reserved_pending_wrong_type_and_stale_files_are_not_references(self):
        held = self.card("reserved", "ocean", "held")
        (self.root/held["image"]).unlink()
        self.card("waiting", "ocean", "unapproved")
        self.card("approved", "ocean", "other", typ="d20")
        (self.root/"dice").mkdir()
        (self.root/"dice"/"index.json").write_text("not a current source of truth")
        self.assertEqual(self.suggestions(self.card("check")), [None])

    def test_missing_marks_low_contrast_and_color_disagreement_withhold(self):
        self.card("approved", "ocean", "a")
        query = self.card(copies=2)
        query["labels"]["dice"][0]["mark"] = None
        self.assertIsNone(self.suggestions(query)[0])
        self.assertEqual(self.suggestions(self.card(ink="#115e74")), [None])
        self.assertEqual(self.suggestions(self.card(ink="#f98404")), [None])
        self.assertEqual(self.suggestions(self.card(body="#ea172f")), [None])

    def test_texture_and_same_print_lettering_disagreement_withhold(self):
        self.card("approved", "ocean", "a")
        self.assertEqual(self.suggestions(self.card(pattern=True)), [None])
        self.card("approved", "ocean", "a", print_text="6")
        query = self.card(print_text="6")
        query["labels"]["dice"][0]["text"] = "1"
        self.assertEqual(self.suggestions(query), [None])


if __name__ == "__main__":
    unittest.main()
