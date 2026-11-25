from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app
from pronunciation import find_unmapped_acronyms, prepare_tts_text
from thumbnail_studio import generate_thumbnail_set


class CoreTests(unittest.TestCase):
    def test_twenty_one_hook_formulas_load(self):
        self.assertEqual(len(app.load_hook_formulas()), 21)

    def test_glossary_plural_acronyms_are_readable(self):
        spoken = prepare_tts_text("NVIDIA GPUs use APIs and LLMs with CUDA.")
        self.assertIn("G P U's", spoken)
        self.assertIn("A P I's", spoken)
        self.assertIn("L L M's", spoken)
        self.assertEqual(find_unmapped_acronyms("NVIDIA GPUs use APIs and LLMs with CUDA."), [])

    def test_title_thumbnail_pairing_linter_flags_duplicate_words(self):
        result = app.lint_title_thumbnail("The Secret Power of AI", "THE POWER OF AI")
        self.assertEqual(result["status"], "REVIEW")

    def test_thumbnail_engine_outputs_three_distinct_1280x720_designs(self):
        import imageio_ffmpeg
        import subprocess
        from PIL import Image
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory(prefix="ytai_test_") as temp:
            folder = Path(temp)
            clips = []
            for i, hue in enumerate((10, 110, 210), 1):
                clip = folder / f"clip_{i}.mp4"
                subprocess.run([
                    ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=12:duration=1.4",
                    "-vf", f"hue=h={hue}:s=1.3,drawbox=x={60*i}:y=60:w=200:h=180:color=white@0.3:t=fill",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)
                ], check=True, capture_output=True)
                clips.append(clip)
            outputs = generate_thumbnail_set(clips, "Why AI Needs Power", "THE POWER PROBLEM", folder / "out", "Technology")
            for key in ("A_HERO", "B_SPLIT", "C_TRIPTYCH", "DEFAULT"):
                with Image.open(outputs[key]) as image_file:
                    self.assertEqual(image_file.size, (1280, 720))
            signatures = {outputs[key].read_bytes()[:2048] for key in ("A_HERO", "B_SPLIT", "C_TRIPTYCH")}
            self.assertEqual(len(signatures), 3)
            self.assertTrue(outputs["OPTIONS"].is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
