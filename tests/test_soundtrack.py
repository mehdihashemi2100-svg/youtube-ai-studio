import queue
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import app
from soundtrack import generate_ambient_bed, generate_transition_fx


class SoundtrackTests(unittest.TestCase):
    def test_procedural_audio_is_stereo_and_has_requested_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = generate_ambient_bed(Path(tmp) / 'bed.wav', seconds=60)
            with wave.open(str(p), 'rb') as w:
                self.assertEqual(w.getnchannels(), 2)
                self.assertEqual(w.getframerate(), 22050)
                self.assertAlmostEqual(w.getnframes() / w.getframerate(), 60, delta=.01)
            self.assertGreater(p.stat().st_size, 1_000_000)

    def test_transition_effects_match_video_duration_and_are_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = generate_transition_fx(Path(tmp) / 'fx.wav', [10, 12, 8], total_seconds=30)
            with wave.open(str(p), 'rb') as w:
                self.assertEqual(w.getnchannels(), 2)
                self.assertAlmostEqual(w.getnframes() / w.getframerate(), 30, delta=.02)
                frames = w.readframes(w.getnframes())
            self.assertGreater(p.stat().st_size, 100_000)
            self.assertTrue(any(frames))

    def test_empty_music_folder_creates_local_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(app, 'choose_youtube_audio_library_track', return_value=('', None)):
                p, meta = app.discover_background_music(str(root / 'empty'), root, queue.Queue(), target_seconds=60)
            self.assertTrue(Path(p).is_file())
            self.assertIn('procedural', meta['generation'])
            self.assertTrue((root / 'MUSIC_SOURCE.txt').is_file())


if __name__ == '__main__':
    unittest.main()
