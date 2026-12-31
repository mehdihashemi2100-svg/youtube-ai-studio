"""Exercises the GUI code paths with a fake Tk (no display needed): layout code, config snapshot and worker glue."""
from __future__ import annotations

import inspect
import csv
import queue
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
import tkinter as tk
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
        self.assertEqual(cfg["duration"], "120")
        self.assertIn("Mehdi Smart Studio", studio.root.title.call_args[0][0])
        self.assertTrue(cfg["piper_fallback"])
        self.assertEqual(cfg["clips_per_scene"], 6)
        studio.clips_per_scene.set("abc")
        self.assertEqual(studio.snapshot()["clips_per_scene"], 6)

    def test_voice_ui_uses_piper_backup_not_windows_sapi(self):
        studio, _ = self.make_app()
        cfg = studio.snapshot()
        self.assertTrue(cfg["piper_fallback"])
        self.assertTrue(hasattr(studio, "voice_sample_btn"))
        self.assertTrue(hasattr(studio, "voice_sample_stop_btn"))
        self.assertFalse(hasattr(studio, "piper_fallback_test_btn"))
        self.assertTrue(hasattr(studio, "open_output_btn"))
        self.assertTrue(hasattr(studio, "help_btn"))
        self.assertFalse(hasattr(studio, "sapi"))
        self.assertFalse(hasattr(studio, "voice_name"))

    def test_guide_opens_as_an_in_app_tabbed_window_not_a_text_editor(self):
        source = inspect.getsource(app.StudioApp.show_guide)
        self.assertIn("tk.Toplevel", source)
        self.assertIn("Guide.TNotebook", source)
        self.assertNotIn("os.startfile", source)
        self.assertNotIn("START_HERE_FA.txt", source)

    def test_animation_style_info_uses_text_hover_not_a_click_or_image_guide(self):
        build_source = inspect.getsource(app.StudioApp._build)
        style_button_block = build_source.split("self.animation_style_info_btn =", 1)[1].split(
            "# Source credentials", 1
        )[0]
        self.assertIn('bind("<Enter>", self._show_animation_style_tooltip)', style_button_block)
        self.assertIn('bind("<Leave>", self._schedule_animation_style_tooltip_close)', style_button_block)
        self.assertNotIn("command=", style_button_block)
        source = inspect.getsource(app.StudioApp)
        self.assertNotIn("def open_animation_style_guide", source)
        self.assertNotIn("_animation_style_guide_window", source)

    def test_animation_style_help_matches_selected_style(self):
        studio = object.__new__(app.StudioApp)
        studio.animation_style = FakeVar("Anime / Motion Comic")
        help_item = studio._current_animation_style_help()
        self.assertEqual(help_item["key"], "anime_motion_comic")
        self.assertIn("موشن‌کمیک", help_item["title"])
        self.assertIn("شخصیت", help_item["purpose"])
        studio.animation_style.set("Sketchbook")
        self.assertEqual(studio._current_animation_style_help()["key"], "sketchbook")

    def test_animation_style_tooltip_is_text_only_and_uses_selected_style(self):
        studio = object.__new__(app.StudioApp)
        studio.animation_style = FakeVar("Anime / Motion Comic")
        studio.root = mock.MagicMock()
        studio.root.winfo_screenwidth.return_value = 1920
        studio.root.winfo_screenheight.return_value = 1080
        studio.animation_style_info_btn = mock.MagicMock()
        studio.animation_style_info_btn.winfo_rootx.return_value = 100
        studio.animation_style_info_btn.winfo_rooty.return_value = 50
        studio.animation_style_info_btn.winfo_width.return_value = 22
        studio._animation_style_hover_popup = None
        studio._animation_style_hover_close_job = None
        popup = mock.MagicMock()
        popup.winfo_reqwidth.return_value = 380
        popup.winfo_reqheight.return_value = 190
        with mock.patch.object(app.tk, "Toplevel", return_value=popup), \
                mock.patch.object(app.tk, "Frame") as frame_factory, \
                mock.patch.object(app.tk, "Label") as label_factory, \
                mock.patch.object(app.tk, "Canvas") as canvas_factory:
            studio._show_animation_style_tooltip()

        self.assertIs(studio._animation_style_hover_popup, popup)
        popup.wm_overrideredirect.assert_called_once_with(True)
        popup.bind.assert_any_call("<Enter>", studio._cancel_animation_style_tooltip_close)
        popup.bind.assert_any_call("<Leave>", studio._schedule_animation_style_tooltip_close)
        label_texts = [call.kwargs.get("text", "") for call in label_factory.call_args_list]
        self.assertTrue(any("Anime / Motion Comic" in str(value) for value in label_texts))
        self.assertTrue(any("موشن‌کمیک" in str(value) for value in label_texts))
        canvas_factory.assert_not_called()
        self.assertTrue(frame_factory.called)

    def test_animation_style_tooltip_closes_and_cancels_pending_close_job(self):
        studio = object.__new__(app.StudioApp)
        studio.root = mock.MagicMock()
        studio._animation_style_hover_close_job = "after-job"
        popup = mock.MagicMock()
        popup.winfo_exists.return_value = True
        studio._animation_style_hover_popup = popup

        studio._close_animation_style_tooltip()

        studio.root.after_cancel.assert_called_once_with("after-job")
        popup.destroy.assert_called_once()
        self.assertIsNone(studio._animation_style_hover_close_job)
        self.assertIsNone(studio._animation_style_hover_popup)

    def test_detail_popup_is_parented_to_the_guide_not_the_main_window(self):
        studio = object.__new__(app.StudioApp)
        studio.root = mock.MagicMock()
        studio._active_help_popup = None
        studio._help_close_job = None
        studio._cancel_help_popup_close = app.StudioApp._cancel_help_popup_close.__get__(studio)
        studio._draw_help_preview = mock.MagicMock()
        guide = mock.MagicMock()
        anchor = mock.MagicMock()
        anchor.winfo_toplevel.return_value = guide
        anchor.winfo_rootx.return_value = 40
        anchor.winfo_rooty.return_value = 50
        anchor.winfo_width.return_value = 20
        popup = mock.MagicMock()
        with mock.patch.object(app.tk, "Toplevel", return_value=popup) as toplevel, \
             mock.patch.object(app.tk, "Frame"), \
             mock.patch.object(app.tk, "Canvas"), \
             mock.patch.object(app.tk, "Label"):
            studio._show_help_popup(anchor, "title", "purpose", "best for", "example", "style_auto")
        toplevel.assert_called_once_with(guide)

    def test_removed_legacy_animation_hover_helpers(self):
        source = inspect.getsource(app.StudioApp)
        for legacy_name in ("_bind_hover_help", "_selected_style_help", "_show_selected_style_popup"):
            with self.subTest(legacy_name=legacy_name):
                self.assertNotIn(f"def {legacy_name}", source)

    def test_selected_voice_preview_routes_to_the_chosen_engine(self):
        studio, _ = self.make_app()
        for voice_id in (app.KOKORO_DEFAULT_VOICE_ID, app.PIPER_PINNED_VOICE):
            with mock.patch.object(app, "synthesize_voice") as synth, \
                    mock.patch.object(app, "resolve_voice_dir", return_value=Path("test-voices")), \
                    mock.patch.object(app, "wav_duration", return_value=1.25):
                studio._voice_sample_worker(voice_id)
                synth.assert_called_once()
                self.assertEqual(synth.call_args.args[2], voice_id)
                kind, payload = studio.events.get_nowait()
                self.assertEqual(kind, "voice_sample_done")
                self.assertEqual(payload[2], voice_id)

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
            cfg = dict(studio.snapshot(), output=tmp, topic="Test topic", duration="120")
            studio.topic = mock.MagicMock(side_effect=AssertionError("worker must not touch Tk variables"))
            fake_data = {"scenes": [{"heading": "h", "narration": "n", "visual_queries": ["q"]}], "title": "T", "thumbnail_text": "X",
                         "hook_options": [], "selected_hook": "", "word_count": 3, "estimated_minutes": 0.1}
            final = Path(tmp) / "FINAL_DOCUMENTARY.mp4"
            with mock.patch.object(app, "collect_research", return_value=("notes", [])), mock.patch.object(studio, "_pause_for_review", return_value=None), \
                    mock.patch.object(app, "ollama_generate", return_value=fake_data) as generation, \
                    mock.patch.object(app, "discover_footage", return_value=[{"provider": "Pixabay"}]), \
                    mock.patch.object(app, "discover_background_music", return_value=("", None)) as music_search, \
                    mock.patch.object(app, "render_project", return_value=final):
                studio._worker(cfg)
            kinds = []
            while not studio.events.empty():
                kinds.append(studio.events.get()[0])
            self.assertIn("done", kinds)
            self.assertAlmostEqual(generation.call_args.args[1], 2.0, places=4)
            # UI input is 120 seconds; worker converts it to 2 minutes for
            # planning and asks for exactly 120 seconds of music, with no needless padding.
            self.assertEqual(music_search.call_args.kwargs["target_seconds"], 120)
            duration_report = next(Path(tmp).rglob("PROJECT_DURATION.txt"))
            self.assertIn("120 seconds", duration_report.read_text(encoding="utf-8"))

    @unittest.skipUnless(sys.platform == "win32", "real Tk Media Studio smoke test runs on Windows CI")
    def test_media_studio_opens_four_tabs_and_applies_scene_and_clip_order(self):
        from media_studio import MediaStudioReview

        root = tk.Tk()
        window = None
        try:
            root.withdraw()
            with tempfile.TemporaryDirectory() as tmp:
                one_path = Path(tmp) / "one.mp4"
                two_path = Path(tmp) / "two.mp4"
                one_path.write_bytes(b"test media one")
                two_path.write_bytes(b"test media two")
                one = {
                    "provider": "Pexels", "id": "one", "title": "First source",
                    "local_path": str(one_path), "file_sha256": "a" * 64,
                    "rights_review_required": False,
                }
                two = {
                    "provider": "Pixabay", "id": "two", "title": "Second source",
                    "local_path": str(two_path), "file_sha256": "b" * 64,
                    "rights_review_required": False,
                }
                data = {
                    "all_footage": [one, two],
                    "research_sources": [],
                    "scenes": [
                        {"heading": "Scene A", "narration": "This section explains the system.", "footage": [one, two]},
                        {"heading": "Scene B", "narration": "This section describes its operation.", "footage": [one, two]},
                    ],
                }
                window = MediaStudioReview(
                    root, data, on_continue=lambda: None, on_cancel=lambda: None,
                    open_media=lambda _path: None, open_url=lambda _url: None,
                )
                root.update_idletasks()
                self.assertEqual(len(window.notebook.tabs()), 4)
                actual_height = int(window.window.geometry().split("x", 1)[1].split("+", 1)[0])
                self.assertLessEqual(actual_height, root.winfo_screenheight())
                window.move_scene(1)
                self.assertEqual(data["scenes"][0]["heading"], "Scene B")
                window.current_scene = 0
                window._refresh_scenes()
                window.clip_tree.selection_set("clip0")
                window.move_clip(1)
                self.assertEqual([x["id"] for x in data["scenes"][0]["footage"]], ["two", "one"])
        finally:
            if window is not None:
                try:
                    window.window.destroy()
                except Exception:
                    pass
            root.destroy()

    def test_manual_claim_review_is_saved_to_fact_check_queue(self):
        from media_studio import research_claims
        sentence = "The company launched its first chip in 2024."
        data = {
            "scenes": [{"narration": sentence}],
            "claim_reviews": {},
        }
        claim = research_claims(data)[0]
        data["claim_reviews"] = {
            claim["key"]: {
                "confirmed": True,
                "reviewed_at_utc": "2026-12-26T00:00:00Z",
                "source_url": "https://example.com/primary-source",
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            app.write_fact_check_queue(data, [], Path(tmp))
            rows = list(csv.DictReader((Path(tmp) / "FACT_CHECK_QUEUE.csv").open(encoding="utf-8-sig")))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "USER_MARKED_REVIEWED")
        self.assertEqual(rows[0]["user_reviewed_source_url"], "https://example.com/primary-source")
        self.assertIn("self-attestation", rows[0]["editor_notes"])

    def test_worker_error_is_redacted_and_logged_to_file(self):
        studio, _ = self.make_app()
        app._SECRET_VALUES.clear(); app.register_secrets("TOPSECRETKEY1")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(studio.snapshot(), output=tmp, topic="Err topic", duration="120")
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
            cfg = dict(studio.snapshot(), output=tmp, topic="Cancel", duration="120")
            studio.cancel_event.set()
            with mock.patch.object(app, "collect_research", return_value=("", [])):
                studio._worker(cfg)
            kinds = [studio.events.get()[0] for _ in range(studio.events.qsize())]
            self.assertEqual(kinds[-1], "cancelled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
