from __future__ import annotations

import json
import unittest
from pathlib import Path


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
