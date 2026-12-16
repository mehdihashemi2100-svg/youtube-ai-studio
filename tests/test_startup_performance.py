"""Startup regression tests for the Windows desktop launcher."""
from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StartupPerformanceTests(unittest.TestCase):
    def test_importing_the_gui_does_not_load_research_or_media_engines(self):
        code = (
            "import sys; import app; "
            "heavy = {'requests','research_engine','archive_video_sources','footage_rights',"
            "'footage_optimizer','soundtrack','hardware','motion_graphics','dependency_setup',"
            "'animation_skill','numpy','cv2','PIL','faster_whisper','onnxruntime','trafilatura','pypdf'}; "
            "loaded = sorted(heavy.intersection(sys.modules)); "
            "print('EAGER_MODULES=' + ','.join(loaded)); "
            "raise SystemExit(1 if loaded else 0)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_launcher_paints_before_importing_the_main_application(self):
        path = ROOT / "launcher.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        top_level_imports = []
        for node in tree.body:
            if isinstance(node, ast.Import):
                top_level_imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_level_imports.append(node.module)
        self.assertNotIn("app", top_level_imports)
        self.assertIn("root.after(180, load_main_app)", source)
        self.assertIn('importlib.import_module("app")', source)
        self.assertIn("progress.start", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
