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

    def test_animation_style_info_does_not_leave_a_floating_hover_preview(self):
        build_source = inspect.getsource(app.StudioApp._build)
        style_button_block = build_source.split("self.animation_style_info_btn =", 1)[1].split(
            "# Source credentials", 1
        )[0]
        self.assertNotIn(".bind(", style_button_block)

        guide_source = inspect.getsource(app.StudioApp.open_animation_style_guide)
        self.assertIn("self._cancel_help_popup_close()", guide_source)
        self.assertIn("self._close_help_popup()", guide_source)
        self.assertNotIn("_bind_hover_help", guide_source)
        self.assertIn("WM_DELETE_WINDOW", guide_source)
        self.assertIn("self._animation_style_guide_window", guide_source)
        popup_source = inspect.getsource(app.StudioApp._show_help_popup)
        self.assertIn("widget.winfo_toplevel()", popup_source)
        self.assertIn("tk.Toplevel(parent)", popup_source)

    def test_animation_style_guide_closes_its_detail_popup_with_the_guide(self):
        studio = object.__new__(app.StudioApp)
        studio.root = mock.MagicMock()
        studio._animation_style_guide_window = None
        studio._active_help_popup = None
        studio._help_close_job = None
        studio._style_help_items = mock.MagicMock(return_value=[{
            "title": "Auto — انتخاب هوشمند",
            "purpose": "انتخاب سبک پس از تحقیق",
            "best_for": "موضوعات متنوع",
            "example": "یک نمونه",
            "preview": "style_auto",
        }])
        studio._draw_help_preview = mock.MagicMock()
        studio._cancel_help_popup_close = app.StudioApp._cancel_help_popup_close.__get__(studio)
        studio._close_help_popup = app.StudioApp._close_help_popup.__get__(studio)
        win = mock.MagicMock()
        with mock.patch.object(app.tk, "Toplevel", return_value=win), \
             mock.patch.object(app.tk, "Canvas"), \
             mock.patch.object(app.ttk, "Frame"), \
             mock.patch.object(app.ttk, "Label"):
            studio.open_animation_style_guide()

        popup = mock.MagicMock()
        studio._active_help_popup = popup
        close_callback = win.protocol.call_args.args[1]
        close_callback()

        popup.destroy.assert_called_once()
        win.destroy.assert_called_once()
        self.assertIsNone(studio._active_help_popup)
        self.assertIsNone(studio._animation_style_guide_window)

    def test_animation_style_guide_is_single_instance(self):
        studio = object.__new__(app.StudioApp)
        existing = mock.MagicMock()
        existing.winfo_exists.return_value = True
        studio._animation_style_guide_window = existing
        with mock.patch.object(app.tk, "Toplevel") as toplevel:
            studio.open_animation_style_guide()
        existing.deiconify.assert_called_once()
        existing.lift.assert_called_once()
        existing.focus_force.assert_called_once()
        toplevel.assert_not_called()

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

    @unittest.skipUnless(sys.platform == "win32", "real Tk window lifecycle runs on the Windows CI runner")
    def test_real_tk_guide_close_destroys_its_detail_popup(self):
        root = app.tk.Tk()
        try:
            root.withdraw()
            studio = object.__new__(app.StudioApp)
            studio.root = root
            studio._animation_style_guide_window = None
            studio._active_help_popup = None
            studio._help_close_job = None
            studio._style_help_items = app.StudioApp._style_help_items.__get__(studio)
            studio._draw_help_preview = mock.MagicMock()
            studio._cancel_help_popup_close = app.StudioApp._cancel_help_popup_close.__get__(studio)
            studio._close_help_popup = app.StudioApp._close_help_popup.__get__(studio)

            studio.open_animation_style_guide()
            guide = studio._animation_style_guide_window
            self.assertIsNotNone(guide)
            root.update_idletasks()
            anchor = app.ttk.Button(guide, text="تفاصيل")
            anchor.pack()
            root.update_idletasks()

            studio._show_help_popup(
                anchor, "Preview", "Purpose", "Best for", "Example", "style_auto"
            )
            popup = studio._active_help_popup
            self.assertTrue(popup.winfo_exists())
            self.assertIs(popup.master, guide)

            # Invoke the actual WM_DELETE_WINDOW callback registered by Tk.
            close_command = guide.protocol("WM_DELETE_WINDOW")
            self.assertTrue(close_command)
            root.tk.call(close_command)
            root.update_idletasks()

            self.assertFalse(guide.winfo_exists())
            self.assertFalse(popup.winfo_exists())
            self.assertIsNone(studio._active_help_popup)
            self.assertIsNone(studio._animation_style_guide_window)
        finally:
            try:
                root.destroy()
            except Exception:
                pass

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
            },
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
