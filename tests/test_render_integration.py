"""End-to-end render with REAL FFmpeg but SYNTHETIC media (generated test clips, sine-wave 'narration').

This proves the assembly code (frame planning, concat lists, music mix, subtitles, provenance files,
thumbnails) works. It does NOT prove Piper, Ollama, provider APIs or real stock footage on your PC.
"""
from __future__ import annotations

import csv
import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers
import app


def probe_seconds(path: Path) -> float:
    import cv2
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    cap.release()
    return frames / fps


class RenderIntegrationTests(unittest.TestCase):
    def test_kokoro_failure_falls_back_to_piper_when_enabled(self):
        jobs = [("Narration", Path("scene.wav"))]
        voice_dir = Path("test-voices")
        q = queue.Queue()
        with (
            mock.patch.object(app, "synthesize_voice_batch", side_effect=RuntimeError("Kokoro engine failed")),
            mock.patch.object(app, "resolve_voice_dir", return_value=voice_dir),
            mock.patch.object(app, "synthesize_piper_batch") as piper,
        ):
            app.synthesize_voice_jobs_with_fallback(
                jobs, app.KOKORO_DEFAULT_VOICE_ID, voice_dir, True, q,
            )
        piper.assert_called_once_with(jobs, app.PIPER_PINNED_VOICE, voice_dir)
        self.assertIn("switching to the installed Piper backup voice", q.get()[1])

    def test_kokoro_failure_does_not_use_piper_when_backup_is_disabled(self):
        jobs = [("Narration", Path("scene.wav"))]
        with (
            mock.patch.object(app, "synthesize_voice_batch", side_effect=RuntimeError("Kokoro engine failed")),
            mock.patch.object(app, "synthesize_piper_batch") as piper,
        ):
            with self.assertRaisesRegex(RuntimeError, "Kokoro engine failed"):
                app.synthesize_voice_jobs_with_fallback(
                    jobs, app.KOKORO_DEFAULT_VOICE_ID, Path("voices"), False, queue.Queue(),
                )
        piper.assert_not_called()

    def test_selected_piper_primary_does_not_route_through_kokoro(self):
        jobs = [("Narration", Path("scene.wav"))]
        voice_dir = Path("test-voices")
        with (
            mock.patch.object(app, "synthesize_voice_batch") as primary,
            mock.patch.object(app, "synthesize_piper_batch") as backup,
        ):
            app.synthesize_voice_jobs_with_fallback(
                jobs, app.PIPER_PINNED_VOICE, voice_dir, True, queue.Queue(),
            )
        primary.assert_called_once_with(jobs, app.PIPER_PINNED_VOICE, voice_dir)
        backup.assert_not_called()

    def test_full_render_in_a_path_with_spaces_and_persian_letters(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "پروژه تست با فاصله" / "doc 1"
            media = project / "media"
            media.mkdir(parents=True)
            clips = [helpers.make_clip(media / f"c{i}.mp4", 20.0, hue=i * 60) for i in range(3)]
            import hashlib
            items = [{"provider": "Pixabay", "id": str(i), "title": f"clip {i}", "creator": "Jane", "page": f"https://p/{i}",
                      "license": "Pixabay Content License", "license_url": "https://l", "local_path": str(c), "width": 640,
                      "duration": 20, "rights_status": "ok", "file_sha256": hashlib.sha256(str(i).encode()).hexdigest(),
                      "source_scenes": [1,3] if i in (0,1) else [2]} for i, c in enumerate(clips)]
            scenes = [
                {"heading": "A", "narration": "Hello there. This is the first scene of the test.", "footage": [items[0], items[1]]},
                {"heading": "B", "narration": "A shorter second scene.", "footage": [dict(items[2])]},
                {"heading": "C", "narration": "Third scene with some more words in it to take longer to say.", "footage": [items[1], dict(items[0], reused_from_scene=1)]},
            ]
            data = {"scenes": scenes, "all_footage": items, "title": "Test Title", "thumbnail_text": "TEST TEXT", "topic": "Testing",
                    "description": "d", "tags": ["a"], "selected_hook": "Hello there.", "selected_hook_formula": "F"}
            lengths = {"Hello": 4.2, "A shorter": 2.6, "Third": 5.1}
            def fake_piper(text, out_path, voice, voice_dir):
                seconds = next(v for k, v in lengths.items() if text.startswith(k))
                helpers.make_wav(Path(out_path), seconds)
            music = Path(tmp) / "music.wav"
            helpers.make_wav(music, 3.0)
            q: queue.Queue = queue.Queue()
            with mock.patch.object(app, "synthesize_piper_batch", side_effect=lambda jobs, voice, directory: [fake_piper(text, path, voice, directory) for text, path in jobs]):
                final = app.render_project(data, project, "voice", False, "", str(music), {"title": "music"}, q, quality="720p")
            self.assertTrue(final.is_file())
            expected = sum(lengths.values())
            self.assertAlmostEqual(probe_seconds(final), expected, delta=0.25)
            import cv2
            cap = cv2.VideoCapture(str(final)); self.assertEqual((int(cap.get(3)), int(cap.get(4))), (720, 1280)); cap.release()
            format_report = (project / "VIDEO_FORMAT.txt").read_text(encoding="utf-8")
            self.assertIn("9:16", format_report)
            self.assertIn("YouTube Shorts", format_report)
            for name in ("subtitles.srt", "SUBTITLE_STATUS.txt", "CHAPTERS.txt", "SHORTS_SUGGESTIONS.csv", "VIDEO_FORMAT.txt", "FINAL_QC_CHECKLIST.txt",
                         "TIMELINE.csv", "PROVENANCE.json", "COPYRIGHT_REPORT.csv", "COPYRIGHT_REPORT.txt",
                         "YOUTUBE_UPLOAD.txt", "THUMBNAIL.jpg", "THUMBNAIL_OPTIONS.jpg", "HOOK_OPTIONS.txt"):
                self.assertTrue((project / name).is_file(), name)
            if app.ffmpeg_has_filter(app.get_ffmpeg(), "subtitles"):
                self.assertIn("burned into", (project / "SUBTITLE_STATUS.txt").read_text(encoding="utf-8").lower())
            self.assertIn("CHAPTERS", (project / "YOUTUBE_UPLOAD.txt").read_text(encoding="utf-8"))
            with (project / "TIMELINE.csv").open(encoding="utf-8-sig") as timeline_file:
                rows = list(csv.DictReader(timeline_file))
            self.assertEqual(len(rows), 5)
            self.assertAlmostEqual(float(rows[-1]["timeline_start_s"]) + float(rows[-1]["duration_s"]), expected, delta=0.05)
            self.assertEqual(rows[-1]["reused_from_scene"], "1")
            prov = json.loads((project / "PROVENANCE.json").read_text(encoding="utf-8"))
            self.assertEqual(len(prov["assets"]), 3)
            self.assertTrue((media / "c0.mp4.license.json").is_file(), "licence record must travel with the file")
            self.assertEqual(json.loads((media / "c0.mp4.license.json").read_text(encoding="utf-8"))["license"], "Pixabay Content License")

    def test_render_without_music_and_cancel(self):
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "p"; (project / "media").mkdir(parents=True)
            clip = helpers.make_clip(project / "media" / "c.mp4", 8.0)
            clip2 = helpers.make_clip(project / "media" / "c2.mp4", 8.0, hue=80)
            item = {"provider": "Pixabay", "id": "1", "title": "t", "local_path": str(clip), "width": 640, "duration": 8, "file_sha256":"hash1"}
            item2 = {"provider": "Pexels", "id": "2", "title": "t2", "local_path": str(clip2), "width": 640, "duration": 8, "file_sha256":"hash2"}
            data = {"scenes": [{"heading": "A", "narration": "One scene only.", "footage": [item,item2]}], "all_footage": [item,item2], "title": "T", "topic": "x"}
            with mock.patch.object(app, "synthesize_piper_batch", side_effect=lambda jobs, v, d: [helpers.make_wav(Path(o), 3.0) for t, o in jobs]):
                final = app.render_project(data, project, "v", False, "", "", None, queue.Queue(), quality="720p")
                self.assertAlmostEqual(probe_seconds(final), 3.0, delta=0.2)
                ev = threading.Event(); ev.set()
                with self.assertRaises(app.CancelledError):
                    app.render_project(data, project, "v", False, "", "", None, queue.Queue(), cancel=ev)

    def test_unused_second_download_does_not_satisfy_two_source_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp)/"p";media=project/"media";media.mkdir(parents=True)
            first=media/"first.mp4";first.write_bytes(b"first")
            second=media/"second.mp4";second.write_bytes(b"second")
            item={"provider":"Pixabay","id":"a","local_path":str(first),"file_sha256":"a"}
            unused={"provider":"Pexels","id":"b","local_path":str(second),"file_sha256":"b"}
            data={"scenes":[{"heading":"A","narration":"One sentence.","footage":[item]}],"all_footage":[item,unused],"title":"T","topic":"x"}
            with mock.patch.object(app,"synthesize_piper_batch",side_effect=lambda jobs,v,d:[helpers.make_wav(Path(o),1.5) for t,o in jobs]):
                with self.assertRaisesRegex(RuntimeError,"distinct approved video source"):
                    app.render_project(data,project,"v",False,"","",None,queue.Queue(),quality="720p")

    def test_scene_without_footage_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            data = {"scenes": [{"heading": "A", "narration": "x.", "footage": []}], "title": "T"}
            with mock.patch.object(app, "synthesize_piper_batch", side_effect=lambda jobs, v, d: [helpers.make_wav(Path(o), 1.5) for t, o in jobs]):
                with self.assertRaisesRegex(RuntimeError, "no approved downloaded footage"):
                    app.render_project(data, project, "v", False, "", "", None, queue.Queue())

    def test_run_cmd_reports_timeouts_and_failures(self):
        import sys
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            app.run_cmd([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.5)
        with self.assertRaisesRegex(RuntimeError, "Command failed"):
            app.run_cmd([sys.executable, "-c", "import sys; sys.exit(3)"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
