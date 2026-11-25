from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from animation_skill import (
    find_skill_dir,
    load_faceless_explainer_prompt,
    load_faceless_explainer_skill,
)


class AnimationSkillTests(unittest.TestCase):
    def test_bundled_skill_is_found_and_loadable(self):
        root = Path(__file__).resolve().parents[1]
        folder = find_skill_dir(root)
        self.assertIsNotNone(folder)
        skill = load_faceless_explainer_skill(root)
        self.assertIn("Upstream", skill)
        self.assertIn("Review and render gates", skill)

    def test_compact_directive_contains_scene_motion_and_evidence_rules(self):
        root = Path(__file__).resolve().parents[1]
        prompt = load_faceless_explainer_prompt(root)
        for phrase in ("visual_summary", "GSAP", "do not invent", "100% 2D", "real video footage"):
            self.assertIn(phrase.lower(), prompt.lower())

    def test_missing_skill_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_faceless_explainer_prompt(tmp)

    def test_prompt_has_bounded_size_for_small_local_models(self):
        prompt = load_faceless_explainer_prompt(max_chars=2200)
        self.assertLessEqual(len(prompt), 2200)
        self.assertGreater(len(prompt), 700)


if __name__ == "__main__":
    unittest.main(verbosity=2)
