"""Startup regression tests for the Windows desktop launcher."""
from __future__ import annotations

import ast
import importlib.util
import os
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class StartupPerformanceTests(unittest.TestCase):
    def test_launcher_version_matches_version_file(self):
        spec = importlib.util.spec_from_file_location("studio_launcher", ROOT / "launcher.py")
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(spec)
        self.assertIsNotNone(spec.loader)
        spec.loader.exec_module(module)
        expected = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
        self.assertEqual(module.APP_VERSION, expected)

    def test_frozen_launcher_reads_version_beside_executable(self):
        spec = importlib.util.spec_from_file_location("studio_frozen_launcher", ROOT / "launcher.py")
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(spec)
        self.assertIsNotNone(spec.loader)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp_dir:
            app_dir = Path(temp_dir)
            internal_dir = app_dir / "_internal"
            internal_dir.mkdir()
            (app_dir / "VERSION.txt").write_text("9.8.7\n", encoding="utf-8")
            with (
                mock.patch.object(module.sys, "_MEIPASS", str(internal_dir), create=True),
                mock.patch.object(module.sys, "executable", str(app_dir / "MehdiSmartStudio.exe")),
            ):
                self.assertEqual(module._read_app_version(), "9.8.7")

    def test_startup_diagnostics_report_each_real_stage(self):
        source = (ROOT / "launcher.py").read_text(encoding="utf-8")
        self.assertIn('record("splash_visible")', source)
        self.assertIn('record("app_import_complete")', source)
        self.assertIn('record("main_window_ready", status="ready")', source)
        self.assertIn('"app_import_seconds"', source)
        self.assertIn('"gui_build_seconds"', source)
        self.assertIn("MEHDI_STUDIO_STARTUP_METRICS", source)

    def test_launcher_sets_the_actual_window_and_taskbar_identity(self):
        source = (ROOT / "launcher.py").read_text(encoding="utf-8")
        self.assertIn("SetCurrentProcessExplicitAppUserModelID", source)
        self.assertIn("root.iconbitmap(str(icon_path))", source)
        self.assertIn("root.iconphoto(True, root._studio_icon_photo)", source)


    def test_windows_process_age_helper_measures_native_process_lifetime(self):
        if os.name != "nt":
            self.skipTest("Windows process creation time is only available on Windows.")
        spec = importlib.util.spec_from_file_location("studio_process_timer", ROOT / "launcher.py")
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(spec)
        self.assertIsNotNone(spec.loader)
        spec.loader.exec_module(module)
        elapsed = module._process_elapsed_seconds()
        self.assertIsNotNone(elapsed)
        self.assertGreaterEqual(elapsed, 0.0)

    def test_animation_style_selector_uses_anime_motion_comic_hover_help(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn('values=["Auto", "Sketchbook", "Cinematic", "Anime / Motion Comic"]', source)
        self.assertIn('self.animation_style_info_btn.bind("<Enter>", self._show_animation_style_tooltip)', source)
        self.assertIn('self.animation_style_info_btn.bind("<Leave>", self._schedule_animation_style_tooltip_close)', source)
        self.assertIn('"Anime / Motion Comic": "anime_motion_comic"', source)
        self.assertNotIn("command=self.open_animation_style_guide", source)
        self.assertNotIn("def open_animation_style_guide", source)

    def test_installer_shortcuts_use_the_approved_ico_file(self):
        source = (ROOT / "INSTALLER_SETUP.iss").read_text(encoding="utf-8")
        self.assertIn('IconFilename: "{app}\\_internal\\assets\\app_icon.ico"', source)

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

    def test_all_pyinstaller_specs_use_real_one_folder_layout(self):
        main_spec = (ROOT / "YouTubeAIStudio.spec").read_text(encoding="utf-8")
        piper_spec = (ROOT / "PiperWorker.spec").read_text(encoding="utf-8")
        kokoro_spec = (ROOT / "KokoroWorker.spec").read_text(encoding="utf-8")
        for name, source in (
            ("main app", main_spec),
            ("Piper worker", piper_spec),
            ("Kokoro worker", kokoro_spec),
        ):
            with self.subTest(package=name):
                self.assertIn("exclude_binaries=True", source)
                self.assertIn("COLLECT(exe, a.binaries, a.datas", source)
        self.assertNotIn(
            "exe = EXE(pyz, a.scripts, a.binaries, a.datas",
            main_spec,
        )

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
        self.assertIn("root.after(180, begin_import)", source)
        self.assertIn('importlib.import_module("app")', source)
        self.assertIn("threading.Thread(", source)
        self.assertIn("root.after(80, poll_import_result)", source)
        self.assertIn("progress.start", source)
        self.assertIn("panel.place(relx=0, rely=0, relwidth=1, relheight=1)", source)

    def test_launcher_reports_baseexception_from_background_import(self):
        source = (ROOT / "launcher.py").read_text(encoding="utf-8")
        self.assertIn("except BaseException as exc:", source)
        self.assertIn('loaded.put((None, (message, traceback.format_exc())))', source)

    def test_ffmpeg_threads_are_capped_by_available_memory(self):
        import app
        with mock.patch.object(app, "memory_status_gb", return_value=(4.0, 0.9)):
            self.assertEqual(app.recommended_ffmpeg_threads(), 2)
        with mock.patch.object(app, "memory_status_gb", return_value=(8.0, 2.0)):
            self.assertLessEqual(app.recommended_ffmpeg_threads(), 3)

    def test_ffmpeg_subprocess_is_given_bounded_thread_options(self):
        import app
        with (
            mock.patch.object(app, "recommended_ffmpeg_threads", return_value=2),
            mock.patch.object(app.subprocess, "run") as process,
        ):
            process.return_value.returncode = 0
            app.run_cmd(["ffmpeg", "-y", "-i", "input.mp4", "output.mp4"], timeout=4)
        args = process.call_args.args[0]
        self.assertIn("-filter_threads", args)
        self.assertIn("-filter_complex_threads", args)
        self.assertEqual(args[args.index("-threads") + 1], "2")
        self.assertLess(args.index("-threads"), len(args) - 1)

    def test_pipeline_event_loop_processes_a_bounded_batch(self):
        import app
        studio = object.__new__(app.StudioApp)
        studio.events = __import__("queue").Queue()
        for index in range(120):
            studio.events.put(("log", f"log {index}"))
        studio._write_log = mock.MagicMock()
        studio.root = mock.MagicMock()
        studio._poll()
        self.assertEqual(studio._write_log.call_count, 80)
        self.assertEqual(studio.events.qsize(), 40)
        self.assertEqual(studio.root.after.call_args.args[0], 25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
