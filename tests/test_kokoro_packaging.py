from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import types
import wave
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import app
import kokoro_worker


class FakeResponse:
    def __init__(self, blocks):
        self.blocks = blocks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size):
        yield from self.blocks


class KokoroPackagingTests(unittest.TestCase):
    def test_kokoro_af_heart_is_the_default_and_piper_is_still_available(self):
        self.assertEqual(app.KOKORO_DEFAULT_VOICE_ID, "kokoro_af_heart")
        self.assertEqual(app.KOKORO_VOICE_ID, "af_heart")
        self.assertEqual(app.PIPER_PINNED_VOICE, "en_US-ljspeech-medium")

    def test_voice_dispatch_uses_kokoro_for_default_voice(self):
        jobs = [("Hello", Path("one.wav"))]
        with patch.object(app, "kokoro_voice_dir", return_value=Path("kokoro-assets")), \
             patch.object(app, "synthesize_kokoro_batch") as synth, \
             patch.object(app, "synthesize_piper_batch") as piper:
            app.synthesize_voice_batch(jobs, app.KOKORO_DEFAULT_VOICE_ID, Path("ignored"))
        synth.assert_called_once_with(jobs, Path("kokoro-assets"))
        piper.assert_not_called()

    def test_voice_dispatch_keeps_piper_as_fallback(self):
        jobs = [("Hello", Path("one.wav"))]
        voice_dir = Path("piper-assets")
        with patch.object(app, "synthesize_kokoro_batch") as synth, \
             patch.object(app, "synthesize_piper_batch") as piper:
            app.synthesize_voice_batch(jobs, app.PIPER_PINNED_VOICE, voice_dir)
        piper.assert_called_once_with(jobs, app.PIPER_PINNED_VOICE, voice_dir)
        synth.assert_not_called()

    def test_kokoro_assets_are_only_ready_with_manifest_and_expected_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            model_data = b"model"
            voices_data = b"voices"
            (folder / app.KOKORO_MODEL_FILENAME).write_bytes(model_data)
            (folder / app.KOKORO_VOICES_FILENAME).write_bytes(voices_data)
            manifest = {
                "model_sha256": app.KOKORO_MODEL_SHA256,
                "voices_sha256": app.KOKORO_VOICES_SHA256,
                "default_voice": "af_heart",
            }
            (folder / "KOKORO_ASSETS_MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(app, "KOKORO_MODEL_SIZE", len(model_data)), \
                 patch.object(app, "KOKORO_VOICES_SIZE", len(voices_data)):
                self.assertTrue(app.kokoro_assets_ready(folder))
                (folder / app.KOKORO_VOICES_FILENAME).write_bytes(b"bad")
                self.assertFalse(app.kokoro_assets_ready(folder))

    def test_kokoro_asset_download_is_atomic_and_sha256_verified(self):
        payload = b"verified Kokoro test model"
        expected = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "model.onnx"
            with patch.object(app.requests, "get", return_value=FakeResponse([payload])):
                app._download_verified_asset("https://example.invalid/model", target, len(payload), expected)
            self.assertEqual(target.read_bytes(), payload)
            self.assertFalse(target.with_name(target.name + ".download").exists())

    def test_kokoro_asset_download_rejects_bad_hash_without_publishing_file(self):
        payload = b"corrupted Kokoro test model"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "model.onnx"
            with patch.object(app.requests, "get", return_value=FakeResponse([payload])):
                with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                    app._download_verified_asset("https://example.invalid/model", target, len(payload), "0" * 64)
            self.assertFalse(target.exists())

    def test_kokoro_worker_creates_real_24khz_af_heart_wav_with_mock_engine(self):
        class FakeEngine:
            def __init__(self, model, voices):
                self.model = model
                self.voices = voices

            def get_voices(self):
                return ["af_heart"]

            def create(self, text, voice, speed, lang):
                self.assertions = (voice, lang, speed)
                return np.zeros(24000, dtype=np.float32), 24000

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = root / "model.onnx"
            voices = root / "voices.bin"
            model.write_bytes(b"model")
            voices.write_bytes(b"voices")
            output = root / "out.wav"
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "model": str(model),
                "voices": str(voices),
                "jobs": [{"text": "Test narration", "voice": "af_heart", "output": str(output)}],
            }), encoding="utf-8")
            fake_package = types.SimpleNamespace(Kokoro=FakeEngine)
            with patch.dict(sys.modules, {"kokoro_onnx": fake_package}):
                self.assertEqual(kokoro_worker.synthesize_manifest(manifest), 0)
            with wave.open(str(output), "rb") as wav:
                self.assertEqual(wav.getframerate(), 24000)
                self.assertEqual(wav.getnchannels(), 1)
                self.assertGreater(wav.getnframes(), 20000)

    def test_kokoro_worker_rejects_missing_af_heart_voice(self):
        class FakeEngine:
            def __init__(self, *args):
                pass

            def get_voices(self):
                return ["af_sarah"]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = root / "model.onnx"
            voices = root / "voices.bin"
            model.write_bytes(b"model")
            voices.write_bytes(b"voices")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "model": str(model),
                "voices": str(voices),
                "jobs": [{"text": "Test narration", "voice": "af_heart", "output": str(root / "out.wav")}],
            }), encoding="utf-8")
            with patch.dict(sys.modules, {"kokoro_onnx": types.SimpleNamespace(Kokoro=FakeEngine)}):
                self.assertEqual(kokoro_worker.synthesize_manifest(manifest), 1)
            self.assertFalse((root / "out.wav").exists())
            self.assertTrue(manifest.with_suffix(".error.txt").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
