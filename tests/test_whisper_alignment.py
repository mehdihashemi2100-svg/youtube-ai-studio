from __future__ import annotations
import csv
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from whisper_alignment import align_reference_words, write_word_level_timing
import app


class WhisperWordAlignmentTests(unittest.TestCase):
    def test_recognised_words_map_to_authored_text_monotonically(self):
        rows = align_reference_words(
            "NVIDIA released a new processor.",
            [
                {"word": " NVIDIA", "start": 0.08, "end": 0.40, "probability": 0.95},
                {"word": " released", "start": 0.42, "end": 0.79, "probability": 0.92},
                {"word": " a", "start": 0.81, "end": 0.91, "probability": 0.98},
                {"word": " new", "start": 0.94, "end": 1.20, "probability": 0.96},
                {"word": " processor", "start": 1.22, "end": 1.85, "probability": 0.91},
            ], duration=2.0, scene_no=1, global_offset=3.0)
        self.assertEqual([x["word"].rstrip(".") for x in rows], ["NVIDIA", "released", "a", "new", "processor"])
        self.assertTrue(all(rows[i]["start_s"] <= rows[i+1]["start_s"] for i in range(len(rows)-1)))
        self.assertTrue(all(x["end_s"] > x["start_s"] for x in rows))
        self.assertTrue(all(x["timing_method"].startswith("whisper_") for x in rows))
        self.assertGreaterEqual(rows[0]["start_s"], 3.0)

    def test_unrecognised_technical_term_keeps_fallback_timestamp(self):
        rows = align_reference_words("The new H100 accelerator works.", [
            {"word": " The", "start": 0.1, "end": 0.25},
            {"word": " new", "start": 0.3, "end": 0.5},
            {"word": " accelerator", "start": 0.8, "end": 1.3},
            {"word": " works", "start": 1.4, "end": 1.8},
        ], 2.0, 2)
        h100 = next(x for x in rows if x["word"].startswith("H100"))
        self.assertEqual(h100["timing_method"], "fallback_estimate_unmatched_to_audio")
        self.assertTrue(h100["end_s"] > h100["start_s"])

    def test_write_word_level_files_with_mocked_whisper_model(self):
        class FakeWord:
            def __init__(self, word, start, end):
                self.word, self.start, self.end, self.probability = word, start, end, 0.9
        class FakeSegment:
            words = [FakeWord("Hello", 0.0, 0.3), FakeWord("world", 0.4, 0.9)]
        class FakeModel:
            def transcribe(self, *args, **kwargs):
                self.kwargs = kwargs
                return [FakeSegment()], types.SimpleNamespace(language="en")
        class FakeWhisperModel:
            def __init__(self, *args, **kwargs):
                self.instance = FakeModel()
            def transcribe(self, *args, **kwargs):
                return self.instance.transcribe(*args, **kwargs)
        module = types.SimpleNamespace(WhisperModel=FakeWhisperModel)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "voice.wav"; audio.write_bytes(b"test")
            with mock.patch.dict(sys.modules, {"faster_whisper": module}):
                report = write_word_level_timing(
                    [{"narration": "Hello world."}], [audio], [1.2],
                    root / "WORD_TIMING.csv", root / "subtitles.srt", root / "models")
            self.assertEqual(report["model"], "tiny.en")
            self.assertTrue((root / "WORD_TIMING.csv").is_file())
            self.assertTrue((root / "subtitles.srt").is_file())
            self.assertTrue((root / "WORD_TIMING_REPORT.json").is_file())
            content = (root / "subtitles.srt").read_text(encoding="utf-8")
            self.assertIn("Hello world", content)

    def test_pinned_model_revision_is_fixed_in_runtime_module(self):
        import whisper_alignment
        self.assertEqual(whisper_alignment.EXPECTED_MODEL_REVISION,
                         "0d3d19a32d3338f10357c0889762bd8d64bbdeba")

    def test_prepare_subtitles_uses_asr_path_when_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); q = __import__("queue").Queue()
            audio = root / "one.wav"; audio.write_bytes(b"x")
            fake_report = {"word_count": 2, "timing_methods": {"whisper_word_timestamp": 2}, "warning": "review"}
            with mock.patch("whisper_alignment.write_word_level_timing", return_value=fake_report) as mocked, \
                 mock.patch.object(app, "memory_status_gb", return_value=(8.0, 5.0)):
                result = app.prepare_subtitles([{"narration": "hello world"}], [1.0], [audio], root, q, True)
            mocked.assert_called_once()
            self.assertEqual(result, fake_report)
            self.assertTrue((root / "WORD_TIMING_REPORT.txt").exists())

    def test_prepare_subtitles_default_keeps_estimated_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); q = __import__("queue").Queue()
            audio = root / "one.wav"; audio.write_bytes(b"x")
            with mock.patch.object(app, "make_srt") as make, mock.patch.object(app, "write_word_timing_estimate") as estimate:
                result = app.prepare_subtitles([{"narration": "hello"}], [1.0], [audio], root, q, False)
            make.assert_called_once()
            estimate.assert_called_once()
            self.assertIn("estimated", result["method"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
