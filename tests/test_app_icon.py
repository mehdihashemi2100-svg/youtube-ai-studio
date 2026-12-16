from __future__ import annotations

import unittest
from pathlib import Path

from prepare_app_icon import build_icon


class AppIconTests(unittest.TestCase):
    def test_build_validates_approved_multisize_windows_icon(self):
        assets = Path(__file__).resolve().parents[1] / "assets"
        png_path, ico_path = build_icon(assets)
        self.assertTrue(png_path.is_file())
        self.assertTrue(ico_path.is_file())
        self.assertGreater(png_path.stat().st_size, 10_000)
        self.assertGreater(ico_path.stat().st_size, 10_000)
        from PIL import Image
        with Image.open(ico_path) as icon:
            self.assertEqual(icon.format, "ICO")
            self.assertTrue({(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}.issubset(icon.ico.sizes()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
