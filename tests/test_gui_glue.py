"""Exercises the GUI code paths with a fake Tk (no display needed): layout code, config snapshot and worker glue."""
from __future__ import annotations

import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401
import app


class FakeVar:
    def __init__(self, value=None):
        self._v = value
    def get(self):
        return self._v
    def set(self, v):
        self._v = v


class GuiGlueTests(unittest.TestCase):
    def make_app(self):
        fake_tk = mock.MagicMock()
        fake_tk.StringVar, fake_tk.BooleanVar = FakeVar, FakeVar
        root = mock.MagicMock()
        root.winfo_screenheight.return_value = 768
        with mock.patch.object(app, "tk", fake_tk), mock.patch.object(app, "ttk", mock.MagicMock()), \
                mock.patch.object(app, "load_saved_api_keys", return_value={"pixabay": "SAVEDKEY12345"}):
            studio = app.StudioApp(root)
        deadline = time.monotonic() + 2.0
        while studio.events.empty() and time.monotonic() < deadline:
            time.sleep(0.01)
        studio._poll()
        return studio, root

    def test_window_fits_a_768px_screen_and_snapshot_is_complete(self):
        studio, root = self.make_app()
        geometry = root.geometry.call_args[0][0]
        self.assertLessEqual(int(geometry.split("x")[1]), 768 - 90)
        cfg = studio.snapshot()
        self.assertEqual(cfg["pixabay"], "SAVEDKEY12345")
        self.assertEqual(cfg["voice"], app.KOKORO_DEFAULT_VOICE_ID)
        self.assertIn("Mehdi's YouTube AI Studio", studio.root.title.call_args[0][0])
        self.assertTrue(cfg["piper_fallback"])
        self.assertEqual(cfg["clips_per_scene"], 6)
        studio.clips_per_scene.set("abc")
        self.assertEqual(studio.snapshot()["clips_per_scene"], 6)

    def test_voice_ui_uses_piper_backup_not_windows_sapi(self):
        studio, _ = self.make_app()
        cfg = studio.snapshot()
        self.assertTrue(cfg["piper_fallback"])
        self.assertTrue(hasattr(studio, "piper_fallback_test_btn"))
        self.assertTrue(hasattr(studio, "open_output_btn"))
        self.assertTrue(hasattr(studio, "help_btn"))
        self.assertFalse(hasattr(studio, "sapi"))
        self.assertFalse(hasattr(studio, "voice_name"))

    def test_hook_selector_contains_all_21_options_and_explains_manual_choice(self):
        studio, _ = self.make_app()
        self.assertEqual(len(studio.hook_names), 22)  # Auto plus the 21 named formulas
        self.assertEqual(studio.hook_names[0], "Auto — choose best fit")
        self.assertFalse(hasattr(studio, "hook_info_btn"))
        self.assertFalse(hasattr(studio, "hook_guide_btn"))
        studio.hook_choice.set("The Statistic")
        studio._on_hook_choice_changed()
        self.assertIn("کاربرد:", studio.hook_description_var.get())
        self.assertIn("عدد واقعی", studio.hook_description_var.get())

    def test_model_download_retry_resets_progress_bar(self):
        studio, _ = self.make_app()
        studio.model.set("qwen3:4b")
        studio.events.put(("local_ai_setup_progress", {
            "model": "qwen3:4b",
            "message": "دانلود مدل متوقف شده است؛ تلاش مجدد 2 از 3.",
        }))
        studio._poll()
        self.assertEqual(studio.model_download_progress.configure.call_args.kwargs["value"], 0)

    def test_worker_pipeline_glue_and_no_tk_access(self):
        studio, _ = self.make_app()
        studio.output.set("unused")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(studio.snapshot(), output=tmp, topic="Test topic", duration="2")
            studio.topic = mock.MagicMock(side_effect=AssertionError("worker must not touch Tk variables"))
            fake_data = {"scenes": [{"heading": "h", "narration": "n", "visual_queries": ["q"]}], "title": "T", "thumbnail_text": "X",
                         "hook_options": [], "selected_hook": "", "word_count": 3, "estimated_minutes": 0.1}
            final = Path(tmp) / "FINAL_DOCUMENTARY.mp4"
            with mock.patch.object(app, "collect_research", return_value=("notes", [])), mock.patch.object(studio, "_pause_for_review", return_value=None), \
                    mock.patch.object(app, "ollama_generate", return_value=fake_data), \
                    mock.patch.object(app, "discover_footage", return_value=[{"provider": "Pixabay"}]), \
                    mock.patch.object(app, "discover_background_music", return_value=("", None)), \
                    mock.patch.object(app, "render_project", return_value=final):
                studio._worker(cfg)
            kinds = []
            while not studio.events.empty():
                kinds.append(studio.events.get()[0])
            self.assertIn("done", kinds)

    def test_worker_error_is_redacted_and_logged_to_file(self):
        studio, _ = self.make_app()
        app._SECRET_VALUES.clear(); app.register_secrets("TOPSECRETKEY1")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(studio.snapshot(), output=tmp, topic="Err topic", duration="2")
            with mock.patch.object(app, "collect_research", return_value=("", [])), \
                    mock.patch.object(app, "ollama_generate", side_effect=RuntimeError("boom https://x/?key=TOPSECRETKEY1")):
                studio._worker(cfg)
            kind, value = [studio.events.get() for _ in range(studio.events.qsize())][-1]
            self.assertEqual(kind, "error")
            self.assertNotIn("TOPSECRETKEY1", value)
            logs = list(Path(tmp).rglob("ERROR_LOG.txt"))
            self.assertEqual(len(logs), 1)
            self.assertNotIn("TOPSECRETKEY1", logs[0].read_text(encoding="utf-8"))

    def test_cancel_event_produces_cancelled_event(self):
        studio, _ = self.make_app()
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(studio.snapshot(), output=tmp, topic="Cancel", duration="2")
            studio.cancel_event.set()
            with mock.patch.object(app, "collect_research", return_value=("", [])):
                studio._worker(cfg)
            kinds = [studio.events.get()[0] for _ in range(studio.events.qsize())]
            self.assertEqual(kinds[-1], "cancelled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
