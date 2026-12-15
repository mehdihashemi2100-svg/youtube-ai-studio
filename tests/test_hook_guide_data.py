from __future__ import annotations

import json
import unittest
from pathlib import Path

import app


class HookGuideDataTests(unittest.TestCase):
    def test_all_21_hooks_have_persian_help_and_examples(self):
        payload = json.loads((Path(__file__).resolve().parents[1] / "hooks.json").read_text(encoding="utf-8"))
        hooks = payload.get("hooks", [])
        self.assertEqual(len(hooks), 21)
        for hook in hooks:
            self.assertTrue(hook.get("name"))
            self.assertTrue(hook.get("purpose_fa"), hook.get("name"))
            self.assertTrue(hook.get("best_for_fa"), hook.get("name"))
            self.assertTrue(hook.get("example_fa"), hook.get("name"))
        self.assertEqual(len(app.load_hook_formulas()), 21)

    def test_pyinstaller_places_standalone_json_files_at_resource_root(self):
        spec = (Path(__file__).resolve().parents[1] / "YouTubeAIStudio.spec").read_text(encoding="utf-8")
        self.assertIn("destination = '.' if p.is_file() else name", spec)


if __name__ == "__main__":
    unittest.main(verbosity=2)
