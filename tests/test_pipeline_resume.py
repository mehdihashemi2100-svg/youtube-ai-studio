from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from pipeline_resume import (
    RESUME_MANIFEST,
    load_resume_project,
    mark_resume_complete,
    save_resume_state,
)


class PipelineResumeTests(unittest.TestCase):
    def _project(self, root: Path) -> Path:
        project = root / "Documentary_Projects" / "resume_test"
        media = project / "media"
        media.mkdir(parents=True)
        items = []
        for name, provider in (("one.mp4", "Pexels"), ("two.mp4", "Pixabay")):
            path = media / name
            path.write_bytes((name + "-synthetic-test-media").encode("utf-8"))
            items.append({
                "provider": provider,
                "id": name,
                "title": name,
                "local_path": str(path),
                "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "rights_review_required": False,
                "rights_user_confirmed": False,
            })
        data = {
            "topic": "Resume integration test",
            "project_mode": "documentary_footage",
            "title": "Resume test",
            "research_sources": [],
            "claim_reviews": {},
            "all_footage": items,
            "scenes": [
                {"heading": "Scene 1", "narration": "A short, general explanation.",
                 "visual_queries": ["technology"], "footage": items},
            ],
        }
        (project / "storyboard.json").write_text(json.dumps(data), encoding="utf-8")
        return project

    def _settings(self):
        return {
            "voice": "kokoro_af_heart",
            "piper_fallback": True,
            "music_folder": "",
            "quality": "auto",
            "precise_word_timing": False,
            "duration_seconds": 120,
            "pexels": "DO_NOT_STORE_THIS_API_KEY",
            "api_key": "DO_NOT_STORE_THIS_API_KEY",
        }

    def test_resume_manifest_round_trip_and_secret_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(Path(tmp))
            path = save_resume_state(project, self._settings())
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("DO_NOT_STORE_THIS_API_KEY", raw)
            data, settings, manifest = load_resume_project(project)
            self.assertEqual(len(data["scenes"]), 1)
            self.assertEqual(settings["duration_seconds"], 120)
            self.assertEqual(manifest["status"], "ready_to_render")
            self.assertTrue((project / RESUME_MANIFEST).is_file())

    def test_resume_refuses_modified_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(Path(tmp))
            save_resume_state(project, self._settings())
            (project / "media" / "one.mp4").write_bytes(b"modified after editorial approval")
            with self.assertRaisesRegex(ValueError, "changed after review"):
                load_resume_project(project)

    def test_completed_project_is_not_resumable(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(Path(tmp))
            save_resume_state(project, self._settings())
            mark_resume_complete(project)
            with self.assertRaisesRegex(ValueError, "not resumable"):
                load_resume_project(project)

    def test_resume_requires_valid_documentary_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(Path(tmp))
            with self.assertRaisesRegex(ValueError, "duration"):
                save_resume_state(project, {"duration_seconds": 30})


if __name__ == "__main__":
    unittest.main(verbosity=2)
