from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from media_studio import (
    active_assets,
    asset_key,
    claim_review_key,
    research_claims,
    move_clip_data,
    move_scene_data,
    review_blockers,
    sync_scene_asset_links,
)


class MediaStudioDataTests(unittest.TestCase):
    def _asset(self, path: Path, identity: str, **extra):
        path.write_bytes(b"small synthetic media fixture")
        item = {
            "provider": "Pexels",
            "id": identity,
            "title": f"Clip {identity}",
            "local_path": str(path),
            "file_sha256": identity * 4,
            "rights_review_required": True,
            "rights_user_confirmed": False,
        }
        item.update(extra)
        return item

    def test_asset_key_is_stable_across_display_metadata_changes(self):
        a = {"provider": "Pexels", "id": "123", "title": "Original"}
        b = {"provider": "Pexels", "id": "123", "title": "Renamed"}
        self.assertEqual(asset_key(a), asset_key(b))

    def test_scene_reorder_moves_whole_scene_and_refreshes_source_indexes(self):
        first = {"heading": "First", "narration": "first narration", "footage": [{"provider": "Pexels", "id": "a"}]}
        second = {"heading": "Second", "narration": "second narration", "footage": [{"provider": "Pexels", "id": "b"}]}
        data = {"scenes": [first, second], "all_footage": [first["footage"][0], second["footage"][0]]}
        self.assertTrue(move_scene_data(data, 0, 1))
        self.assertEqual(data["scenes"][0]["heading"], "Second")
        self.assertEqual(data["scenes"][0]["narration"], "second narration")
        self.assertEqual(data["scenes"][1]["footage"][0]["id"], "a")
        self.assertEqual(data["all_footage"][0]["source_scenes"], [2])
        self.assertEqual(data["all_footage"][1]["source_scenes"], [1])
        self.assertFalse(move_scene_data(data, 1, 1))

    def test_clip_reorder_changes_renderer_input_order(self):
        scene = {"footage": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
        self.assertTrue(move_clip_data(scene, 0, 1))
        self.assertEqual([x["id"] for x in scene["footage"]], ["b", "a", "c"])
        self.assertFalse(move_clip_data(scene, 2, 1))

    def test_active_assets_contains_only_assets_assigned_to_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            used = self._asset(root / "used.mp4", "a")
            unused = self._asset(root / "unused.mp4", "b")
            data = {"all_footage": [used, unused], "scenes": [{"footage": [used]}]}
            self.assertEqual([x["id"] for x in active_assets(data)], ["a"])

    def test_review_blockers_require_two_real_files_and_manual_rights_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            one = self._asset(root / "one.mp4", "a")
            two = self._asset(root / "two.mp4", "b")
            scene = {"footage": [one, two]}
            data = {"scenes": [scene], "all_footage": [one, two]}
            self.assertIn("مجوز", " ".join(review_blockers(data)))
            one["rights_user_confirmed"] = True
            two["rights_user_confirmed"] = True
            self.assertEqual(review_blockers(data), [])

    def test_review_blockers_reject_missing_scene_coverage(self):
        data = {"scenes": [{"footage": []}], "all_footage": []}
        self.assertTrue(review_blockers(data))

    def test_research_claims_flag_high_risk_sentences_and_use_manual_reviews(self):
        sentence = "The company launched its first chip in 2024."
        data = {"scenes": [{"narration": sentence}]}
        claims = research_claims(data)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["priority"], "High")
        data["claim_reviews"] = {
            claim_review_key(1, sentence, data["scenes"][0]["scene_id"]): {"confirmed": True, "reviewed_at_utc": "2026-12-26T00:00:00Z"}
        }
        claims = research_claims(data)
        self.assertTrue(claims[0]["confirmed"])

    def test_fact_check_review_stays_with_its_scene_after_reordering(self):
        sentence = "The company launched its first chip in 2024."
        data = {
            "scenes": [
                {"heading": "Launch", "narration": sentence, "footage": []},
                {"heading": "Background", "narration": "A general background explanation.", "footage": []},
            ],
            "all_footage": [],
            "claim_reviews": {},
        }
        original = research_claims(data)[0]
        data["claim_reviews"][original["key"]] = {"confirmed": True}
        self.assertTrue(move_scene_data(data, 0, 1))
        after = next(claim for claim in research_claims(data) if claim["text"] == sentence)
        self.assertEqual(after["key"], original["key"])
        self.assertTrue(after["confirmed"])

    def test_review_blockers_require_manual_claim_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            one = self._asset(root / "one.mp4", "a")
            two = self._asset(root / "two.mp4", "b")
            one["rights_user_confirmed"] = True
            two["rights_user_confirmed"] = True
            sentence = "The platform launched 120 products in 2024."
            data = {
                "scenes": [{"narration": sentence, "footage": [one, two]}],
                "all_footage": [one, two],
            }
            self.assertIn("تأیید انسانی", " ".join(review_blockers(data)))
            claims = research_claims(data)
            key = claims[0]["key"]
            data["claim_reviews"] = {key: {"confirmed": True}}
            self.assertEqual(review_blockers(data), [])



if __name__ == "__main__":
    unittest.main(verbosity=2)
