from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from hyperframes_engine import (
    HYPERFRAMES_LICENSE,
    HYPERFRAMES_VERSION,
    HyperFramesCancelled,
    HyperFramesRenderError,
    HyperFramesRuntime,
    build_hyperframes_html,
    render_hyperframes_video,
    resolve_hyperframes_runtime,
    should_use_hyperframes,
    write_hyperframes_project,
    _kind_for_scene,
)


class _FakeProcess:
    def __init__(self, command, returncode=0, **kwargs):
        self.command = command
        self.returncode = returncode
        self.kwargs = kwargs
        self.terminated = False
        self.killed = False

    def communicate(self, timeout=None):
        if self.terminated or self.killed:
            return ("terminated", None)
        if self.returncode == 0:
            output_path = Path(self.command[self.command.index("--output") + 1])
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"M" * 15000)
        return ("render complete", None)

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9


class _SmallOutputProcess(_FakeProcess):
    def communicate(self, timeout=None):
        output_path = Path(self.command[self.command.index("--output") + 1])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"truncated")
        return ("render complete", None)


class HyperFramesEngineTests(unittest.TestCase):
    def setUp(self):
        self.scenes = [
            {"heading": "Inside a processor", "narration": "Silicon transistors process data."},
            {"heading": "The connected network", "narration": "Servers exchange information around the world."},
        ]
        self.durations = [2.0, 3.0]

    def test_composition_obeys_hyperframes_schema_and_uses_finite_gsap_timeline(self):
        html = build_hyperframes_html(self.scenes, self.durations, 720, 1280, "cinematic", 24)
        self.assertIn('data-composition-id="main"', html)
        self.assertIn('data-width="720"', html)
        self.assertIn('data-height="1280"', html)
        self.assertIn('data-fps="24"', html)
        self.assertIn('id="scene-01" class="clip scene" data-start="0.000" data-duration="2.000"', html)
        self.assertIn('id="scene-02" class="clip scene" data-start="2.000" data-duration="3.000"', html)
        self.assertIn("window.__timelines.main = tl", html)
        self.assertIn("tl.to({}, {duration:.01}, 4.990)", html)
        self.assertIn("gsap.timeline({ paused: true })", html)

    def test_skill_visual_directions_select_timeline_comparison_and_process_layouts(self):
        self.assertEqual(_kind_for_scene({"heading": "Product history", "visual_summary": "Timeline of product milestones"}), "timeline")
        self.assertEqual(_kind_for_scene({"heading": "Old vs new architecture", "visual_queries": ["side-by-side comparison"]}), "comparison")
        self.assertEqual(_kind_for_scene({"heading": "How an AI model learns", "visual_summary": "Process flow showing training stages"}), "process_flow")

    def test_composition_uses_visual_summary_as_scene_caption(self):
        scenes = [{"heading": "How the chip works", "narration": "A chip performs calculations.",
                   "visual_summary": "Cutaway diagram showing layers of a processor."}]
        html = build_hyperframes_html(scenes, [3.0], 720, 1280, "cinematic", 24)
        self.assertIn("Cutaway diagram showing layers of a processor.", html)

    def test_three_final_visual_style_presets_are_supported(self):
        scenes = [{"heading": "Inside a processor", "narration": "A silicon processor contains transistors."}]
        styles = ("sketchbook", "cinematic", "anime_motion_comic")
        outputs = {build_hyperframes_html(scenes, [2.0], 720, 1280, style, 24) for style in styles}
        self.assertEqual(len(outputs), 3)

    def test_composition_uses_local_gsap_asset_and_no_remote_runtime_or_media(self):
        html = build_hyperframes_html(self.scenes, self.durations, 720, 1280)
        lowered = html.lower()
        self.assertIn('<script src="vendor/gsap.min.js"></script>', lowered)
        self.assertNotIn('https://', lowered)
        self.assertNotIn('<link rel="stylesheet"', lowered)
        self.assertNotIn("three.js", lowered)
        self.assertNotIn("webgl", lowered)
        self.assertNotIn("<video", lowered)
        self.assertNotIn("<audio", lowered)
        self.assertNotIn("<canvas", lowered)
        self.assertIn("<svg", lowered)

    def test_invalid_scene_duration_arrays_are_rejected(self):
        with self.assertRaises(ValueError):
            build_hyperframes_html(self.scenes, [2.0], 720, 1280)

    def test_write_project_manifest_marks_no_footage_and_no_3d(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_hyperframes_project(Path(tmp) / "hyperframes_project", self.scenes,
                                             self.durations, 720, 1280, "sketchbook", 24)
            self.assertTrue(path.is_file())
            manifest = json.loads((path.parent / "hyperframes_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["engine"], "HyperFrames")
            self.assertEqual(manifest["version"], HYPERFRAMES_VERSION)
            self.assertEqual(manifest["license"], HYPERFRAMES_LICENSE)
            self.assertEqual(manifest["mode"], "2d_only")
            self.assertFalse(manifest["uses_real_footage"])
            self.assertFalse(manifest["uses_threejs"])
            self.assertEqual(manifest["external_assets"], [])

    def test_write_project_copies_private_gsap_to_local_vendor_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "gsap.min.js"
            source.write_bytes(b"G" * 60000)
            html_path = write_hyperframes_project(root / "project", self.scenes, self.durations,
                                                  720, 1280, gsap_asset=source)
            target = html_path.parent / "vendor" / "gsap.min.js"
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), source.read_bytes())

    def test_hyperframes_is_selected_only_with_adequate_total_and_free_ram(self):
        self.assertFalse(should_use_hyperframes(4.0, 2.8))
        self.assertFalse(should_use_hyperframes(8.0, 2.0))
        self.assertFalse(should_use_hyperframes(None, None))
        self.assertTrue(should_use_hyperframes(8.0, 3.2))

    def test_resolver_returns_none_when_private_runtime_is_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(resolve_hyperframes_runtime(tmp))

    def test_renderer_invokes_pinned_runtime_and_returns_frame_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gsap = root / "runtime" / "gsap.min.js"
            gsap.parent.mkdir(parents=True)
            gsap.write_bytes(b"G" * 60000)
            runtime = HyperFramesRuntime(root / "node" / "node.exe", root / "cli" / "hyperframes.mjs", root / "browser", gsap=gsap)
            output = root / "render output.mp4"
            with mock.patch("hyperframes_engine.resolve_hyperframes_runtime", return_value=runtime), \
                 mock.patch("hyperframes_engine.subprocess.Popen", side_effect=lambda command, **kw: _FakeProcess(command, **kw)) as popen:
                report = render_hyperframes_video("/usr/bin/ffmpeg", self.scenes, self.durations, output,
                                                  720, 1280, resource_dir=root, output_fps=24, quality="standard")
            self.assertTrue(output.is_file())
            self.assertEqual(report["backend"], "HyperFrames")
            self.assertEqual(report["source_fps"], 24)
            self.assertEqual(report["frames_rendered"], 120)
            self.assertEqual(report["duration_s"], 5.0)
            self.assertFalse(report["three_d_used"])
            cmd = popen.call_args.args[0]
            self.assertIn("render", cmd)
            self.assertIn("--output", cmd)
            self.assertNotIn("-c", cmd)
            self.assertIn("--fps", cmd)
            self.assertIn("24", cmd)
            env = popen.call_args.kwargs["env"]
            self.assertEqual(env["HYPERFRAMES_NO_TELEMETRY"], "1")
            self.assertEqual(env["HYPERFRAMES_NO_UPDATE_CHECK"], "1")
            self.assertEqual(env["HYPERFRAMES_SKIP_SKILLS"], "1")

    def test_renderer_raises_on_cli_failure_without_leaving_partial_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gsap = root / "gsap.min.js"; gsap.write_bytes(b"G" * 60000)
            runtime = HyperFramesRuntime(root / "node.exe", root / "hyperframes.mjs", gsap=gsap)
            output = root / "broken.mp4"
            def failed_process(command, **kwargs):
                proc = _FakeProcess(command, returncode=2, **kwargs)
                return proc
            with mock.patch("hyperframes_engine.resolve_hyperframes_runtime", return_value=runtime), \
                 mock.patch("hyperframes_engine.subprocess.Popen", side_effect=failed_process):
                with self.assertRaises(HyperFramesRenderError):
                    render_hyperframes_video("/usr/bin/ffmpeg", self.scenes, self.durations, output, 720, 1280)
            self.assertFalse(output.exists())
            self.assertFalse((root / "broken.hyperframes.partial.mp4").exists())

    def test_renderer_removes_too_small_partial_when_cli_exits_successfully(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gsap = root / "gsap.min.js"
            gsap.write_bytes(b"G" * 60000)
            runtime = HyperFramesRuntime(root / "node.exe", root / "hyperframes.mjs", gsap=gsap)
            output = root / "small-output.mp4"
            with mock.patch("hyperframes_engine.resolve_hyperframes_runtime", return_value=runtime), \
                 mock.patch("hyperframes_engine.subprocess.Popen",
                            side_effect=lambda command, **kwargs: _SmallOutputProcess(command, **kwargs)):
                with self.assertRaises(HyperFramesRenderError):
                    render_hyperframes_video("/usr/bin/ffmpeg", self.scenes, self.durations, output, 720, 1280)
            self.assertFalse(output.exists())
            self.assertFalse((root / "small-output.hyperframes.partial.mp4").exists())

    def test_user_cancellation_stops_hyperframes_without_fallback_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gsap = root / "gsap.min.js"; gsap.write_bytes(b"G" * 60000)
            runtime = HyperFramesRuntime(root / "node.exe", root / "hyperframes.mjs", gsap=gsap)
            output = root / "cancelled.mp4"
            cancel = threading.Event()
            cancel.set()
            made = []
            def create_process(command, **kwargs):
                proc = _FakeProcess(command, **kwargs)
                made.append(proc)
                return proc
            with mock.patch("hyperframes_engine.resolve_hyperframes_runtime", return_value=runtime), \
                 mock.patch("hyperframes_engine.subprocess.Popen", side_effect=create_process):
                with self.assertRaises(HyperFramesCancelled):
                    render_hyperframes_video("/usr/bin/ffmpeg", self.scenes, self.durations, output, 720, 1280,
                                             cancel_event=cancel)
            self.assertTrue(made[0].terminated)
            self.assertFalse(output.exists())
            self.assertFalse((root / "cancelled.hyperframes.partial.mp4").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
