"""Publish disposable fixtures without touching the installed reader."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_capture


class Publish(unittest.TestCase):
    def test_capture_requires_the_pinned_detector(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"locator.onnx"
            with self.assertRaisesRegex(FileNotFoundError, "locator.onnx"):
                build_capture.load_locator(path)
            path.write_bytes(b"untrusted")
            with self.assertRaisesRegex(ValueError, "Unexpected detector"):
                build_capture.load_locator(path)
            with patch.object(build_capture, "LOCATOR_HASH", build_capture.sha256(path.read_bytes()).hexdigest()):
                self.assertEqual(build_capture.load_locator(path), path.read_bytes())

    def test_staging_permissions_stay_private_to_the_build(self):
        with TemporaryDirectory() as temp, patch.object(build_capture, "OUT", Path(temp)):
            root = Path(temp)
            app = root/"DiceReader"
            runner = root/"CaptureChecks.exe"
            app.mkdir()
            (app/"local.txt").write_text("preserve")
            with TemporaryDirectory(dir=root) as private:
                source = Path(private)/"DiceReader"
                source.mkdir()
                (source/"DiceReader.exe").write_bytes(b"new")
                check = Path(private)/runner.name
                check.write_bytes(b"checks")
                build_capture.publish([(source,app),(check,runner)])
            self.assertEqual((app/"DiceReader.exe").read_bytes(), b"new")
            self.assertEqual(runner.read_bytes(), b"checks")
            saved, = (root/"capture/previous").glob("*/DiceReader/local.txt")
            self.assertEqual(saved.read_text(), "preserve")
            self.assertFalse(list(root.glob(".publish-*")))
            if os.name == "nt":
                # A build under another account can leave owner-only permissions
                # on the directory, checker or both. Compare to normal siblings.
                (root/"reference").mkdir()
                (root/"reference"/"reader").touch()
                (root/"checker").touch()
                subprocess.run(["powershell.exe", "-NoProfile", "-Command", """
                    $ErrorActionPreference='Stop'
                    function Assert-AccessMatches($actual,$reference) {
                        if ((Get-Acl -LiteralPath $actual).Sddl -ne (Get-Acl -LiteralPath $reference).Sddl) {
                            throw "Unexpected access rules on $actual"
                        }
                    }
                    Assert-AccessMatches DiceReader reference
                    Assert-AccessMatches DiceReader/DiceReader.exe reference/reader
                    Assert-AccessMatches CaptureChecks.exe checker
                """], cwd=root, check=True)


if __name__ == "__main__":
    unittest.main()
