from __future__ import annotations

import json
import queue
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import app
from animation_2d import AnimationCancelledError, classify_scene, render_2d_video, render_scene_frame, _anime_scene_cue
from project_modes import FULL_2D_ANIMATION, DOCUMENTARY_FOOTAGE, validate_project_duration
import helpers


class BuiltIn2DRendererTests(unittest.TestCase):
    def test_scene_classifier_covers_core_technology_types(self):
        samples = [
            ({"heading": "Inside the semiconductor processor", "narration": "silicon transistor"}, "chip"),
            ({"heading": "How a robot arm moves", "narration": "actuator automation"}, "robot"),
            ({"heading": "Satellite orbit", "narration": "space launch"}, "space"),
            ({"heading": "Protect your password", "narration": "cybersecurity encryption"}, "cyber"),
            ({"heading": "Global data centers around the world", "narration": "international undersea cable network"}, "map"),
        ]
        for scene, expected in samples:
            with self.subTest(expected=expected):
                self.assertEqual(classify_scene(scene), expected)

    def test_animated_global_map_frame_changes_over_time(self):
        scene = {"heading": "Global connectivity", "narration": "Undersea cables connect the worldwide network."}
        first = render_scene_frame(scene, scene_index=2, local_time=0.2, duration=5.0, width=360, height=640)
        later = render_scene_frame(scene, scene_index=2, local_time=3.2, duration=5.0, width=360, height=640)
        self.assertEqual(first.size, (360, 640))
        self.assertGreater(np.abs(np.asarray(first, dtype=np.int16) - np.asarray(later, dtype=np.int16)).sum(), 0)


    def test_sketchbook_art_style_is_distinct_from_cinematic(self):
        scene = {"heading": "Inside a processor", "narration": "A semiconductor chip contains billions of transistors."}
        clean = render_scene_frame(scene, 1, 1.2, 4.0, 360, 640, art_style="cinematic")
        sketch = render_scene_frame(scene, 1, 1.2, 4.0, 360, 640, art_style="sketchbook")
        self.assertEqual(clean.size, sketch.size)
        self.assertGreater(np.abs(np.asarray(clean, dtype=np.int16) - np.asarray(sketch, dtype=np.int16)).sum(), 0)

    def test_three_final_art_styles_produce_distinct_visual_treatments(self):
        scene = {"heading": "Inside a processor", "narration": "A semiconductor chip contains billions of transistors."}
        styles = ["sketchbook", "cinematic", "anime_motion_comic"]
        frames = [render_scene_frame(scene, 1, 1.2, 4.0, 360, 640, art_style=style) for style in styles]
        signatures = {np.asarray(frame, dtype=np.uint8).tobytes() for frame in frames}
        self.assertEqual(len(signatures), len(styles))

    def test_anime_motion_comic_frame_has_a_distinct_recurring_character(self):
        scene = {"heading": "A new generation of AI chips",
                 "narration": "A guide character introduces a new processor and explains its design."}
        early = render_scene_frame(scene, 1, 0.7, 4.0, 360, 640, art_style="anime_motion_comic")
        later = render_scene_frame(scene, 3, 2.4, 4.0, 360, 640, art_style="anime_motion_comic")
        cinematic = render_scene_frame(scene, 1, 0.7, 4.0, 360, 640, art_style="cinematic")
        self.assertEqual(early.size, (360, 640))
        self.assertEqual(early.mode, "RGB")
        self.assertGreater(np.abs(np.asarray(early, dtype=np.int16) - np.asarray(later, dtype=np.int16)).sum(), 0)
        self.assertGreater(np.abs(np.asarray(early, dtype=np.int16) - np.asarray(cinematic, dtype=np.int16)).sum(), 0)

    def test_anime_story_changes_pose_and_expression_for_story_beats(self):
        self.assertEqual(_anime_scene_cue({"heading":"A new generation is unveiled","narration":"A breakthrough arrives."}),("reveal","excited","NEW!"))
        self.assertEqual(_anime_scene_cue({"heading":"A serious security risk","narration":"An attack exposes a vulnerability."}),("warning","serious","ALERT"))
        self.assertEqual(_anime_scene_cue({"heading":"Why does the robot fail?","narration":"How does it work?"}),("thinking","curious","WHY?"))

    def test_anime_story_motion_comic_render_changes_over_time(self):
        scene={"heading":"A security breach creates a serious risk","narration":"A dangerous vulnerability is exposed."}
        a=render_scene_frame(scene,2,.3,5.0,360,640,art_style="anime_motion_comic")
        b=render_scene_frame(scene,2,2.7,5.0,360,640,art_style="anime_motion_comic")
        self.assertEqual(a.size,(360,640))
        self.assertGreater(np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16)).sum(),0)

    def test_removed_character_cartoon_key_falls_back_to_sketchbook(self):
        scene = {"heading": "Inside a processor", "narration": "A semiconductor chip contains transistors."}
        removed = render_scene_frame(scene, 1, 1.2, 4.0, 360, 640, art_style="character_cartoon")
        default = render_scene_frame(scene, 1, 1.2, 4.0, 360, 640, art_style="sketchbook")
        self.assertTrue(np.array_equal(np.asarray(removed), np.asarray(default)))

    def test_frame_is_vertical_rgb_image(self):
        frame = render_scene_frame(
            {"heading": "Inside a processor", "narration": "The processor moves data between cores."},
            scene_index=1, local_time=1.2, duration=4.0, width=360, height=640,
        )
        self.assertEqual(frame.size, (360, 640))
        self.assertEqual(frame.mode, "RGB")

    def test_standalone_renderer_makes_playable_vertical_video(self):
        import imageio_ffmpeg
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "2D sample.mp4"
            scenes = [
                {"heading": "Inside a processor", "narration": "Silicon moves information."},
                {"heading": "The network", "narration": "Data travels between connected nodes."},
            ]
            result = render_2d_video(imageio_ffmpeg.get_ffmpeg_exe(), scenes, [1.5, 1.5], out,
                                     360, 640, source_fps=8, output_fps=24)
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 10000)
            self.assertEqual(result["scene_kinds"], ["chip", "network"])
            cap = cv2.VideoCapture(str(out))
            self.assertTrue(cap.isOpened())
            self.assertEqual((int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))), (360, 640))
            self.assertAlmostEqual(cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS), 3.0, delta=0.25)
            cap.release()

    def test_cancel_leaves_no_partial_output(self):
        import imageio_ffmpeg
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cancelled.mp4"
            ev = threading.Event(); ev.set()
            with self.assertRaises(AnimationCancelledError):
                render_2d_video(imageio_ffmpeg.get_ffmpeg_exe(), [{"heading": "Robot"}], [2.0], out,
                                360, 640, cancel_event=ev, source_fps=8)
            self.assertFalse(out.exists())
            self.assertFalse((Path(tmp) / "cancelled.partial.mp4").exists())

    def test_2d_duration_is_limited_to_shorts(self):
        validate_project_duration(FULL_2D_ANIMATION, 3)
        with self.assertRaises(ValueError):
            validate_project_duration(FULL_2D_ANIMATION, 4)
        validate_project_duration(DOCUMENTARY_FOOTAGE, 30)

    def test_full_2d_export_is_separate_and_has_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "2D Project"
            project.mkdir()
            scenes = [
                {"heading": f"Scene {i}", "narration": f"This is the voice test for scene {i}.", "visual_queries": ["processor animation"]}
                for i in range(1, 5)
            ]
            data = {
                "project_mode": FULL_2D_ANIMATION, "scenes": scenes,
                "title": "A technology explained", "thumbnail_text": "HOW IT WORKS",
                "description": "An animated explainer.", "tags": ["technology", "animation"],
                "selected_hook": "A machine can do more than it seems.",
            }
            music = Path(tmp) / "music.wav"
            helpers.make_wav(music, 8.0)

            def fake_voice_jobs(jobs, voice_id, voice_dir, use_piper_fallback, events):
                for _text, path in jobs:
                    helpers.make_wav(Path(path), 1.0)

            with mock.patch.object(app, "synthesize_voice_jobs_with_fallback", side_effect=fake_voice_jobs), \
                 mock.patch.object(app, "create_thumbnail", return_value={}):
                final = app.render_full_2d_project(data, project, app.KOKORO_DEFAULT_VOICE_ID, True, "", str(music),
                                                   {"title": "test music"}, queue.Queue(), quality="720p")
            self.assertTrue(final.is_file())
            self.assertEqual(final.name, "FINAL_2D_ANIMATION.mp4")
            cap = cv2.VideoCapture(str(final))
            self.assertEqual((int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))), (720, 1280))
            duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
            cap.release()
            self.assertAlmostEqual(duration, 4.0, delta=0.3)
            self.assertTrue((project / "voiceover.wav").is_file())
            self.assertTrue((project / "subtitles.srt").is_file())
            self.assertTrue((project / "VIDEO_FORMAT.txt").is_file())
            self.assertTrue((project / "YOUTUBE_UPLOAD.txt").is_file())
            self.assertTrue((project / "ANIMATION_RENDER_REPORT.json").is_file())
            report = json.loads((project / "ANIMATION_RENDER_REPORT.json").read_text(encoding="utf-8"))
            self.assertFalse(report["gpu_required"])
            self.assertEqual(report["height"], 1280)
            self.assertNotIn("FOOTAGE_ALLOCATION_REPORT.csv", [x.name for x in project.iterdir()])

    def test_2d_export_refuses_real_footage_assignments(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            data = {"project_mode": FULL_2D_ANIMATION, "scenes": [
                {"heading": f"Scene {i}", "narration": "Say something.", "footage": [{"local_path": "real.mp4"}]}
                for i in range(4)
            ]}
            with self.assertRaisesRegex(RuntimeError, "real-footage assignments"):
                app.render_full_2d_project(data, project, "", True, "", "", None, queue.Queue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
