from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from youtube_publishing import (
    build_publication_metadata,
    hashtags_from_tags,
    local_schedule_to_utc,
    load_publish_queue,
    public_credit_lines,
    save_publish_queue,
    suggested_default_local_schedule,
    validate_publication_metadata,
    write_publication_preview,
)


class YouTubePublishingTests(unittest.TestCase):
    def test_hashtags_are_clean_deduplicated_and_limited(self):
        tags = hashtags_from_tags(
            ["Artificial Intelligence", "AI chips", "Artificial Intelligence", "Cyber-Security"],
            topic="AI chips", limit=5,
        )
        self.assertEqual(tags, ["#ArtificialIntelligence", "#AIChips", "#CyberSecurity"])

    def test_required_credits_are_added_to_public_description(self):
        data = {
            "topic": "AI chips",
            "title": "Inside AI Chips",
            "description": "A technology documentary.",
            "tags": ["AI", "Semiconductors"],
            "all_footage": [
                {
                    "provider": "Wikimedia Commons",
                    "creator": "Jane Creator",
                    "title": "Chip wafer footage",
                    "page": "https://commons.wikimedia.org/wiki/File:Chip.mp4",
                    "license": "CC BY 4.0",
                    "license_url": "https://creativecommons.org/licenses/by/4.0/",
                    "file_sha256": "PRIVATE_HASH_NOT_FOR_DESCRIPTION",
                },
                {
                    "provider": "NASA",
                    "creator": "NASA",
                    "title": "Satellite footage",
                    "page": "https://images.nasa.gov/details/123",
                    "license": "Public Domain",
                    "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                },
            ],
        }
        metadata = build_publication_metadata(data, Path("."))
        self.assertIn("Jane Creator", metadata["description"])
        self.assertIn("CC BY 4.0", metadata["description"])
        self.assertIn("NASA", metadata["description"])
        self.assertTrue(metadata["description"].endswith(" ".join(metadata["hashtags"])))
        self.assertNotIn("PRIVATE_HASH_NOT_FOR_DESCRIPTION", metadata["description"])
        self.assertEqual(len(metadata["hashtags"]), 3)

    def test_required_cc_by_credit_cannot_be_removed_before_upload(self):
        data = {
            "topic": "AI chips",
            "title": "Inside AI Chips",
            "description": "A technology documentary.",
            "tags": ["AI"],
            "all_footage": [{
                "provider": "Wikimedia Commons",
                "creator": "Jane Creator",
                "title": "Chip wafer footage",
                "page": "https://commons.wikimedia.org/wiki/File:Chip.mp4",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
            }],
        }
        metadata = build_publication_metadata(data, Path("."))
        validate_publication_metadata(metadata)
        metadata["description"] = "Attribution accidentally removed."
        with self.assertRaisesRegex(ValueError, "licence-required"):
            validate_publication_metadata(metadata)

    def test_cc_by_credit_requires_a_named_creator(self):
        data = {
            "title": "Inside AI Chips",
            "description": "A technology documentary.",
            "tags": [],
            "all_footage": [{
                "provider": "Wikimedia Commons",
                "creator": "Unknown",
                "title": "Unknown creator clip",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
            }],
        }
        with self.assertRaisesRegex(ValueError, "named creator"):
            build_publication_metadata(data, Path("."))

    def test_private_asset_audit_fields_are_not_public_credits(self):
        lines = public_credit_lines({
            "all_footage": [{
                "provider": "Local test",
                "creator": "Someone",
                "title": "No required credit",
                "file_sha256": "abc123",
                "rights_user_confirmed": True,
            }]
        })
        self.assertEqual(lines, [])

    def test_youtube_metadata_limits_are_checked(self):
        validate_publication_metadata({
            "title": "Valid title",
            "description": "Description #Technology",
            "tags": ["AI", "Technology"],
        })
        with self.assertRaisesRegex(ValueError, "100"):
            validate_publication_metadata({"title": "x" * 101, "description": "", "tags": []})
        with self.assertRaisesRegex(ValueError, "5,000"):
            validate_publication_metadata({"title": "Valid", "description": "x" * 5001, "tags": []})
        with self.assertRaisesRegex(ValueError, "500"):
            validate_publication_metadata({
                "title": "Valid", "description": "",
                "tags": [f"keyword{i:02d}" for i in range(55)],
            })

    def test_default_publish_time_is_tomorrow_at_six_pm_in_the_selected_timezone(self):
        from datetime import datetime, timezone, timedelta
        zone = timezone(timedelta(hours=3, minutes=30))
        current = datetime(2026, 12, 27, 21, 15, tzinfo=zone)
        self.assertEqual(
            suggested_default_local_schedule(current),
            "2026-12-28 18:00",
        )

    def test_local_schedule_is_converted_to_utc_and_must_be_future(self):
        future_local = datetime.now().astimezone() + timedelta(days=2)
        value = future_local.strftime("%Y-%m-%d %H:%M")
        scheduled = local_schedule_to_utc(value, now_utc=datetime.now(timezone.utc))
        self.assertTrue(scheduled.endswith("Z"))
        parsed = datetime.fromisoformat(scheduled.replace("Z", "+00:00"))
        self.assertGreater(parsed, datetime.now(timezone.utc))
        past_local = datetime.now().astimezone() - timedelta(hours=2)
        with self.assertRaisesRegex(ValueError, "future"):
            local_schedule_to_utc(
                past_local.strftime("%Y-%m-%d %H:%M"),
                now_utc=datetime.now(timezone.utc),
            )

    def test_preview_file_contains_the_exact_public_metadata(self):
        data = {
            "topic": "Robotics",
            "title": "Robots at Work",
            "description": "An original technology story.",
            "tags": ["Robotics", "AI"],
            "all_footage": [],
        }
        metadata = build_publication_metadata(data, Path("."))
        with tempfile.TemporaryDirectory() as tmp:
            path = write_publication_preview(Path(tmp), metadata, "2027-01-03 18:30")
            content = path.read_text(encoding="utf-8")
            self.assertIn(metadata["title"], content)
            self.assertIn(metadata["description"], content)
            self.assertIn("2027-01-03 18:30", content)
            self.assertIn("Private provenance reports", content)

    def test_publish_queue_round_trip_and_token_fields_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [{
                "channel_id": "UC_TEST",
                "channel_title": "Test channel",
                "title": "Test video",
                "publish_at_utc": "2027-01-03T18:30:00Z",
                "status": "scheduled",
                "video_id": "video123",
                "video_url": "https://www.youtube.com/watch?v=video123",
                "refresh_token": "DO_NOT_STORE",
                "client_secret": "DO_NOT_STORE",
            }]
            path = save_publish_queue(Path(tmp), rows)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("DO_NOT_STORE", path.read_text(encoding="utf-8"))
            self.assertEqual(load_publish_queue(Path(tmp))[0]["video_id"], "video123")
            self.assertNotIn("refresh_token", saved["items"][0])
            self.assertNotIn("client_secret", saved["items"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
