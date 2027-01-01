"""Check the source and asset hashes used to verify training renders."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import batch_receipt


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.renderer = root / "blender-dice/renderer"
        self.validation = root / "blender-dice/validation"
        self.batch = root / "batch"
        for folder in (self.renderer, self.validation, self.batch):
            folder.mkdir(parents=True)
        self.enterContext(patch.object(batch_receipt, "HERE", self.validation))
        self.write("render_polyhedra", "import geometry\n")
        self.write("geometry", "def draw():\n    from paint import fill\n")
        self.write("paint", "fill = 1\n")
        self.write("render_locator_scenes", "import render_polyhedra\nimport trays\n")
        self.write("trays", "pattern = 0\n")
        self.write("viewer", "zoom = 1\n")
        for name in ("audit_meshes", "audit_pixels"):
            (self.validation / (name + ".py")).write_bytes(b"import audit_geometry\n")
        (self.validation / "audit_geometry.py").write_bytes(b"threshold = 1\n")
        for name in ("settings.json", "pixels.json", "audit.json", "audit.npz", "image.png", "mask.png"):
            (self.batch / name).write_bytes(b"fixture\n")
        row = json.dumps(dict(file="image.png", mask="mask.png"))
        for table in ("labels", "scenes"):
            (self.batch / (table + ".jsonl")).write_bytes(row.encode())
        batch_receipt.mesh(self.batch, self.batch / "audit", batch_receipt.inputs(self.batch))
        batch_receipt.pixels(self.batch, batch_receipt.snapshot(self.batch))

    def write(self, module, code):
        (self.renderer / (module + ".py")).write_bytes(code.encode())

    def test_only_relevant_sources_change_the_receipt(self):
        original = batch_receipt.verify(self.batch)
        background = batch_receipt.inputs(self.batch, background=True)
        self.write("viewer", "zoom = 2\n")
        self.write("geometry", "def draw():\r\n    from paint import fill\r\n")
        (self.validation / "audit_geometry.py").write_bytes(b"threshold = 1\r\n")
        self.assertEqual(background, batch_receipt.inputs(self.batch, background=True))
        self.write("trays", "pattern = 1\n")
        self.assertNotEqual(background, batch_receipt.inputs(self.batch, background=True))
        self.assertEqual(original, batch_receipt.verify(self.batch))
        self.write("paint", "fill = 2\n")
        with self.assertRaisesRegex(ValueError, "rendered inputs changed"):
            batch_receipt.verify(self.batch)

    def test_validator_dependency_is_checked(self):
        (self.validation / "audit_geometry.py").write_bytes(b"threshold = 2\n")
        with self.assertRaisesRegex(ValueError, "Mesh audit"):
            batch_receipt.verify(self.batch)

    def test_asset_bytes_are_exact(self):
        (self.batch / "image.png").write_bytes(b"fixture\r\n")
        with self.assertRaisesRegex(ValueError, "rendered inputs changed"):
            batch_receipt.verify(self.batch)


if __name__ == "__main__":
    unittest.main()
