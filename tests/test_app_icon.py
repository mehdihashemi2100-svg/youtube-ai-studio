from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from prepare_app_icon import build_icon


class AppIconTests(unittest.TestCase):
    def test_build_creates_png_and_multisize_windows_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            png_path, ico_path = build_icon(Path(tmp))
            self.assertTrue(png_path.is_file())
            self.assertTrue(ico_path.is_file())
            self.assertGreater(png_path.stat().st_size, 10_000)
            self.assertGreater(ico_path.stat().st_size, 10_000)
            from PIL import Image
            with Image.open(ico_path) as icon:
                self.assertEqual(icon.format, "ICO")
                self.assertIn((32, 32), icon.ico.sizes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
