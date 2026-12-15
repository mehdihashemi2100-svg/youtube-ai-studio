from __future__ import annotations

import queue
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401
import app


class TimingTests(unittest.TestCase):
    def test_frame_plan_has_no_cumulative_drift(self):
        durations = [7.37, 12.91, 5.05, 33.333, 20.1]
        counts = [2, 3, 1, 2, 3]
        plan = app.plan_segment_frames(durations, counts)
        elapsed = used = 0
        for d, c, frames in zip(durations, counts, plan):
            elapsed += d
            self.assertEqual(len(frames), c)
            used += sum(frames)
            self.assertEqual(used, round(elapsed * app.FPS))      # picture ends exactly where the audio ends

    def test_srt_is_gapless_monotonic_and_ends_with_the_audio(self):
        scenes = [{"narration": "First sentence is here. Second sentence follows it with some more words to read aloud today."},
                  {"narration": "Another scene! With a question? And an ending."}, {"narration": ""}, {"narration": "Last one."}]
        durations = [9.0, 6.5, 2.0, 1.5]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.srt"
            app.make_srt(scenes, durations, path)
            text = path.read_text(encoding="utf-8-sig")
        stamps = re.findall(r"(\d\d):(\d\d):(\d\d),(\d{3}) --> (\d\d):(\d\d):(\d\d),(\d{3})", text)
        vals = [(int(a)*3600+int(b)*60+int(c)+int(d)/1000, int(e)*3600+int(f)*60+int(g)+int(h)/1000) for a, b, c, d, e, f, g, h in stamps]
        for (s, e), nxt in zip(vals, vals[1:] + [None]):
            self.assertLess(s, e)
            if nxt:                                  # silent scenes (no narration) may leave a gap, never an overlap
                self.assertGreaterEqual(nxt[0], e - 0.002)
        self.assertAlmostEqual(vals[-1][1], sum(durations), delta=0.002)
        self.assertNotIn("\n\n\n", text)

    def test_word_timing_estimate_is_monotonic_and_explicitly_not_forced_alignment(self):
        import csv
        scenes=[{"narration":"First word, then the second sentence."},{"narration":"Final words."}]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"WORD_TIMING_ESTIMATE.csv"
            app.write_word_timing_estimate(scenes,[2.0,1.0],path)
            with path.open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
        self.assertGreater(len(rows),5)
        starts=[float(r["start_s"]) for r in rows];ends=[float(r["end_s"]) for r in rows]
        self.assertEqual(starts,sorted(starts))
        self.assertTrue(all(e>s for s,e in zip(starts,ends)))
        self.assertAlmostEqual(ends[-1],3.0,delta=.002)
        self.assertTrue(all("not_forced_alignment" in r["timing_method"] for r in rows))

    def test_caption_chunks_stay_inside_sentences(self):
        chunks = app.split_caption_chunks("One two three. " + " ".join(f"w{i}" for i in range(30)) + ".")
        self.assertEqual(chunks[0][0], "One two three.")
        self.assertTrue(all(len(c.split()) <= 12 for c, _ in chunks))

    def test_render_size_policy(self):
        self.assertEqual(app.choose_render_size("auto", 4.0), (1280, 720))
        self.assertEqual(app.choose_render_size("auto", 7.9), (1920, 1080))
        self.assertEqual(app.choose_render_size("720p", 16), (1280, 720))
        self.assertEqual(app.choose_render_size("1080p", 4), (1920, 1080))
        self.assertEqual(app.choose_render_size("720p", 8, "portrait"), (720, 1280))
        self.assertEqual(app.choose_render_size("1080p", 8, "portrait"), (1080, 1920))

    def test_youtube_output_orientation_changes_at_three_minutes(self):
        under = app.choose_youtube_output_profile(179.99, "1080p", 8)
        exactly = app.choose_youtube_output_profile(180.0, "auto", 4)
        over = app.choose_youtube_output_profile(180.01, "1080p", 8)
        self.assertEqual((under["orientation"], under["aspect_ratio"], under["width"], under["height"]),
                         ("portrait", "9:16", 1080, 1920))
        self.assertEqual((exactly["orientation"], exactly["aspect_ratio"], exactly["width"], exactly["height"]),
                         ("portrait", "9:16", 720, 1280))
        self.assertEqual((over["orientation"], over["aspect_ratio"], over["width"], over["height"]),
                         ("landscape", "16:9", 1920, 1080))


def fake_item(provider, ident, **kw):
    d = {"provider": provider, "id": str(ident), "url": f"https://cdn.example/{provider}/{ident}.mp4", "page": "https://example.com/p",
         "creator": "Jane", "title": f"{provider} {ident}", "duration": 10, "width": 1280, "license": "Pixabay Content License" if provider == "Pixabay" else "Public Domain", "license_url": "https://pixabay.com/service/license-summary/" if provider == "Pixabay" else "https://creativecommons.org/publicdomain/zero/1.0/",
         "license_status": "ALLOWLISTED_PIXABAY_CONTENT_LICENSE" if provider == "Pixabay" else "ALLOWLISTED_PD_CC0_CC_BY", "attribution": "a"}
    d.update(kw)
    return d


class DiscoverFootageTests(unittest.TestCase):
    def run_discover(self, search, scenes, clips=2, **kw):
        def fake_download(url, dest, cancel=None):
            Path(dest).write_bytes(url.encode("utf-8") + b"x" * 100_000)
        q: queue.Queue = queue.Queue()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(app, "pixabay_search", side_effect=search), \
                mock.patch.object(app, "commons_search", return_value=[]), \
                mock.patch.object(app, "nasa_video_search", return_value=[]), \
                mock.patch.object(app, "loc_video_search", return_value=[]), \
                mock.patch.object(app, "internet_archive_video_search", return_value=[]), \
                mock.patch.object(app, "ollama_has_model", return_value=False), \
                mock.patch.object(app, "download_file", side_effect=fake_download) as dl:
            out = app.discover_footage(scenes, "", "PIXKEY123", "", "", "v", False, Path(tmp), q, clips, **kw)
            files = sorted(p.name for p in (Path(tmp) / "media").iterdir())
        return out, files, dl, q

    def test_downloads_only_what_is_used_without_vision(self):
        scenes = [{"heading": "a", "narration": "n", "visual_queries": ["q1"]}]
        out, files, dl, _ = self.run_discover(lambda q, k, n: [fake_item("Pixabay", i) for i in range(6)], scenes, clips=2)
        self.assertGreaterEqual(dl.call_count, 2)  # metadata/visual candidates are scored before selection
        self.assertEqual(len(out), 2)
        self.assertEqual(len(files), 2)  # unselected candidate files are cleaned up

    def test_scene_without_relevant_footage_does_not_reuse_neighbour(self):
        scenes = [{"heading": f"scene topic {i}", "narration": f"topic {i} research data", "visual_queries": [f"distincttopic{i}"]} for i in range(1, 5)]
        def search(q, k, n):
            return [] if q == "distincttopic3" else [fake_item("Pixabay", f"{q}-{i}", title=q) for i in range(4)]
        with self.assertRaisesRegex(RuntimeError, "Missing|not found for every scene"):
            self.run_discover(search, scenes)
        self.assertEqual(scenes[2].get("footage"), [])

    def test_all_scenes_empty_raises(self):
        with self.assertRaises(RuntimeError):
            self.run_discover(lambda q, k, n: [], [{"heading": "a", "narration": "n", "visual_queries": ["q"]}])

    def test_unlisted_licence_is_rejected_before_download(self):
        scenes = [{"heading": "a", "narration": "n", "visual_queries": ["q"]}]
        bad = fake_item("Pixabay", 1, license_status="UNKNOWN_FREE_LABEL")
        good = fake_item("Pixabay", 2)
        good2 = fake_item("Pixabay", 3)
        out, _, dl, _ = self.run_discover(lambda q, k, n: [bad, good, good2], scenes, clips=2)
        urls = [c.args[0] for c in dl.call_args_list]
        self.assertFalse(any("/1.mp4" in u for u in urls))
        self.assertGreaterEqual(len(out), 2)
        self.assertTrue({"2", "3"}.issuperset({x["id"] for x in out}))

    def test_rank_candidates_round_robin_and_short_clips_dropped(self):
        items = [fake_item("Pixabay", 1), fake_item("Pixabay", 2), fake_item("Wikimedia Commons", 3, duration=0), fake_item("Pixabay", 4, duration=2)]
        ranked = app.rank_candidates(items, 3)
        self.assertEqual([x["id"] for x in ranked], ["1", "3", "2"])

    def test_cancel(self):
        import threading
        ev = threading.Event(); ev.set()
        with self.assertRaises(app.CancelledError):
            self.run_discover(lambda q, k, n: [], [{"heading": "a", "narration": "n", "visual_queries": ["q"]}], cancel=ev)


class PronunciationAndThumbnailTests(unittest.TestCase):
    def test_short_acronyms_are_case_sensitive_and_units_attach_to_digits(self):
        from pronunciation import prepare_tts_text
        self.assertEqual(prepare_tts_text("Mr. Smith"), "Mr. Smith")
        self.assertIn("16 gigabytes", prepare_tts_text("It has 16GB."))
        self.assertIn("M R", prepare_tts_text("MR headsets"))

    def test_vectorised_gradient_matches_original_loop(self):
        import thumbnail_studio as ts
        def old(size, direction, strength):
            w, h = size
            ov = ts.Image.new("RGBA", (w, h), (0, 0, 0, 0)); pix = ov.load()
            for x in range(w):
                for y in range(h):
                    if direction == "left": t = 1.0 - x / max(1, w - 1)
                    elif direction == "bottom": t = y / max(1, h - 1)
                    elif direction == "right": t = x / max(1, w - 1)
                    else: t = max(0.0, 1.0 - ((x / w) * 0.55 + (y / h) * 0.45))
                    pix[x, y] = (3, 8, 18, int(max(0, min(strength, (t ** 1.5) * strength))))
            return ov
        for direction in ("left", "bottom", "right", "diag"):
            a, b = old((64, 36), direction, 205), ts._gradient_overlay((64, 36), direction, 205)
            diffs = [abs(p - q) for p, q in zip(a.tobytes(), b.tobytes())]
            self.assertLessEqual(max(diffs), 1, direction)


class InstallerStaticTests(unittest.TestCase):
    """Static checks only - these .bat files are not executed on Linux."""
    ROOT = Path(__file__).resolve().parents[1]

    def test_bat_files_are_ascii_crlf(self):
        for bat in self.ROOT.glob("*.bat"):
            raw = bat.read_bytes()
            raw.decode("ascii")
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), bat.name)

    def test_installer_never_uses_unpinned_py3_and_checks_supported_versions(self):
        text = (self.ROOT / "INSTALL_WINDOWS.bat").read_text()
        self.assertNotIn("py -3 -m venv", text)
        self.assertIn("for %%V in (3.12 3.11 3.13)", text)
        self.assertIn("rmdir /s /q", text)

    def test_echo_lines_have_no_unescaped_parentheses(self):
        for bat in self.ROOT.glob("*.bat"):
            for line in bat.read_text().splitlines():
                s = line.strip()
                if s.lower().startswith("echo "):
                    body = s.replace("^)", "").replace("^(", "")
                    self.assertNotIn("(", body, f"{bat.name}: {s}")
                    self.assertNotIn(")", body, f"{bat.name}: {s}")

    def test_python_gate_in_health_check(self):
        import health_check
        self.assertTrue(health_check.python_supported((3, 12)))
        self.assertFalse(health_check.python_supported((3, 15)))
        self.assertFalse(health_check.python_supported((3, 10)))

    def test_windows_workflow_builds_and_smoke_tests_the_real_installer(self):
        workflow = (self.ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        for required in ("windows-2022", "BUILD_WINDOWS_APP.ps1", "PiperWorker.exe",
                         "en_US-ljspeech-medium.onnx", "python3*.dll",
                         "Install, launch and uninstall", "unins000.exe", "upload-artifact@v4", "_internal", "run_ci_tests.py",
                         "faster_whisper", "Natural Earth"):
            self.assertIn(required, workflow)
        build_script = (self.ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        self.assertIn("prepare_whisper_model.py", build_script)
        self.assertFalse((self.ROOT / ".github" / "workflows" / "build-windows.yml").exists(),
                         "stale v1.0.3 workflow must not be distributed")

    def test_windows_build_script_fails_closed_without_private_runtime_and_keeps_voice_post_install(self):
        script = (self.ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        for required in (r"3\.12;64", "PiperWorker.exe", "prepare_natural_earth_data.py",
                         "prepare_whisper_model.py", "Whisper tiny.en model SHA256",
                         "python3*.dll", "$ResourceDist", "Setup SHA256",
                         "Piper voice: installed after Setup", "FFprobe SHA256", "doctor --json"):
            self.assertIn(required, script)
        self.assertNotIn("prepare_bundled_voice.py", script)

    def test_source_setup_is_explicitly_developer_only(self):
        text = (self.ROOT / "INSTALL_WINDOWS.bat").read_text(encoding="ascii")
        self.assertIn("DEVELOPER SOURCE ENVIRONMENT", text)
        self.assertIn("private Python runtime", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
