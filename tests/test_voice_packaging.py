from __future__ import annotations
import json
import sys
import tempfile
import types
import wave
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import piper_worker
import prepare_bundled_voice


class VoicePackagingTests(unittest.TestCase):
    def test_voice_install_guide_has_direct_pinned_links_and_manual_folder_steps(self):
        root = Path(prepare_bundled_voice.__file__).resolve().parent
        guide = (root / "VOICE_INSTALL_GUIDE_FA.txt").read_text(encoding="utf-8")
        self.assertIn(prepare_bundled_voice.VOICE_REVISION, guide)
        self.assertIn("en_US-ljspeech-medium.onnx", guide)
        self.assertIn("en_US-ljspeech-medium.onnx.json", guide)
        self.assertIn("Open voice folder", guide)
        self.assertIn("MODEL_CARD", guide)

    def test_main_pyinstaller_spec_does_not_embed_user_voice_weights(self):
        root = Path(prepare_bundled_voice.__file__).resolve().parent
        spec = (root / "YouTubeAIStudio.spec").read_text(encoding="utf-8")
        self.assertIn("VOICE_INSTALL_GUIDE_FA.txt", spec)
        self.assertNotIn("'youtube_audio_library', 'voices', 'assets'", spec)
        self.assertIn("voice_readme", spec)

    def test_release_voice_source_is_pinned_to_reviewed_full_commit(self):
        self.assertEqual(prepare_bundled_voice.VOICE_REVISION, "bae641dcb5a608cff81ccaf7ff018baaca1a33e1")
        self.assertIn(prepare_bundled_voice.VOICE_REVISION, prepare_bundled_voice.BASE)

    def test_release_requirements_pin_supported_piper_engine_version(self):
        requirements = (Path(prepare_bundled_voice.__file__).resolve().parent / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("piper-tts==1.8.0", requirements)

    def test_main_app_calls_separate_piper_worker_for_multiple_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            voice_dir = root / "voices"
            voice_dir.mkdir()
            model = voice_dir / "en_US-ljspeech-medium.onnx"
            model.write_bytes(b"model")
            Path(str(model) + ".json").write_text("{}", encoding="utf-8")
            outputs = [root / "one.wav", root / "two.wav"]
            calls = []

            def fake_run(command, timeout=0):
                calls.append((command, timeout))
                manifest = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
                self.assertEqual(len(manifest["jobs"]), 2)
                for job in manifest["jobs"]:
                    out = Path(job["output"])
                    with wave.open(str(out), "wb") as wav_file:
                        wav_file.setnchannels(1); wav_file.setsampwidth(2); wav_file.setframerate(22050)
                        wav_file.writeframes(b"\0\0" * 3000)

            with patch.object(app, "APP_DIR", Path(app.__file__).resolve().parent), patch.object(app, "APP_TEMP_DIR", root / "temp"), \
                 patch.object(app, "run_cmd", side_effect=fake_run):
                app.APP_TEMP_DIR.mkdir()
                app.synthesize_piper_batch([("First scene", outputs[0]), ("Second scene", outputs[1])],
                                           "en_US-ljspeech-medium", voice_dir)
            self.assertEqual(len(calls), 1, "one worker process should load one voice for all scene jobs")
            self.assertEqual(calls[0][0][1], str(Path(app.__file__).resolve().parent / "piper_worker.py"))
            self.assertEqual(calls[0][0][2], "--manifest")
            self.assertTrue(all(path.is_file() for path in outputs))

    def test_requested_voice_resolution_prefers_matching_user_or_bundled_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            user = root / "user" / "voices"
            bundled = root / "bundle" / "voices"
            user.mkdir(parents=True); bundled.mkdir(parents=True)
            with patch.object(app, "VOICE_DIR", user), patch.object(app, "RESOURCE_DIR", root / "bundle"):
                (bundled / "en_US-ljspeech-medium.onnx").write_bytes(b"model")
                Path(str(bundled / "en_US-ljspeech-medium.onnx") + ".json").write_text("{}", encoding="utf-8")
                self.assertEqual(app.resolve_voice_dir("en_US-ljspeech-medium"), bundled)
                (user / "en_US-another-medium.onnx").write_bytes(b"model")
                self.assertEqual(app.resolve_voice_dir("en_US-another-medium"), user)
                Path(str(user / "en_US-another-medium.onnx") + ".json").write_text("{}", encoding="utf-8")
                self.assertEqual(app.resolve_voice_dir("en_US-another-medium"), user)

    def test_separate_piper_worker_generates_multiple_wavs_and_keeps_model_out_of_gui_process(self):
        class FakeVoice:
            def synthesize_wav(self, text, wav_file):
                wav_file.setnchannels(1); wav_file.setsampwidth(2); wav_file.setframerate(22050)
                wav_file.writeframes(b"\0\0" * 3000)
        class FakePiperVoice:
            @staticmethod
            def load(path): return FakeVoice()
        fake = types.SimpleNamespace(PiperVoice=FakePiperVoice)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = root / "voice.onnx"
            model.write_bytes(b"model")
            Path(str(model) + ".json").write_text("{}", encoding="utf-8")
            outputs = [root / "a.wav", root / "b.wav"]
            manifest = root / "job.json"
            manifest.write_text(json.dumps({"model": str(model), "jobs": [
                {"text": "hello", "output": str(outputs[0])},
                {"text": "world", "output": str(outputs[1])},
            ]}), encoding="utf-8")
            with patch.dict(sys.modules, {"piper": fake}):
                self.assertEqual(piper_worker.synthesize_manifest(manifest), 0)
            self.assertTrue(all(x.is_file() and x.stat().st_size > 1000 for x in outputs))

    def test_release_voice_download_keeps_model_card_and_manifest_hashes(self):
        class FakeResponse:
            def __init__(self, content=b"", blocks=None):
                self.content = content
                self.blocks = blocks or []
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def raise_for_status(self): return None
            def iter_content(self, chunk_size):
                yield from self.blocks
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            card = b"License: Public Domain\n\n## Training\nTrained on the LJSpeech public-domain corpus.\n"
            model_block = b"m" * (1024 * 1024)
            config_block = b"{\"audio\":{\"sample_rate\":22050}}" * 50
            def fake_get(url, **kwargs):
                if url.endswith("/MODEL_CARD"):
                    return FakeResponse(content=card)
                if url.endswith(".onnx.json"):
                    return FakeResponse(blocks=[config_block])
                if url.endswith(".onnx"):
                    return FakeResponse(blocks=[model_block] * 10)
                raise AssertionError(url)
            with patch.object(prepare_bundled_voice, "OUT", root), \
                 patch.object(prepare_bundled_voice.requests, "get", side_effect=fake_get):
                self.assertEqual(prepare_bundled_voice.main(), 0)
            self.assertTrue((root / "en_US-ljspeech-medium.MODEL_CARD").is_file())
            self.assertTrue((root / "en_US-ljspeech-medium.onnx").is_file())
            manifest = json.loads((root / "VOICE_BUNDLE_MANIFEST.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["dataset_license"], "public domain")
            self.assertEqual(manifest["revision"], prepare_bundled_voice.VOICE_REVISION)
            self.assertEqual(manifest["piper_engine_version"], "1.8.0")
            self.assertEqual(len(manifest["model_card_sha256"]), 64)
            self.assertEqual(len(manifest["model_sha256"]), 64)
            self.assertEqual(len(manifest["config_sha256"]), 64)

    def test_gui_default_voice_download_uses_pinned_revision_and_writes_hash_manifest(self):
        class FakeResponse:
            def __init__(self, content=b"", blocks=None):
                self.content = content
                self.blocks = blocks or []
                self.url = "https://huggingface.co/rhasspy/piper-voices/resolve/pinned/file"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def raise_for_status(self): return None
            def iter_content(self, chunk_size): yield from self.blocks
        card = b"License: Public Domain\n\n## Training\nTrained from scratch.\n"
        model_block = b"x" * (10 * 1024 * 1024)
        config_block = b"{\"audio\":{\"sample_rate\":22050}}" * 80
        urls = []
        def fake_get(url, **kwargs):
            urls.append(url)
            if url.endswith("/MODEL_CARD"):
                return FakeResponse(content=card)
            if url.endswith(".onnx.json"):
                return FakeResponse(blocks=[config_block])
            if url.endswith(".onnx"):
                return FakeResponse(blocks=[model_block])
            raise AssertionError(url)
        class Events:
            def __init__(self): self.items=[]
            def put(self, item): self.items.append(item)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_app = app.StudioApp.__new__(app.StudioApp)
            fake_app.events = Events()
            with patch.object(app, "VOICE_DIR", root), patch.object(app.requests, "get", side_effect=fake_get):
                fake_app._voice_download_worker("en_US-ljspeech-medium")
            self.assertEqual(len(urls), 3)
            self.assertTrue(all(prepare_bundled_voice.VOICE_REVISION in url for url in urls))
            self.assertTrue(all("/resolve/main/" not in url for url in urls))
            manifest_path = root / "en_US-ljspeech-medium.VOICE_MANIFEST.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["revision"], prepare_bundled_voice.VOICE_REVISION)
            self.assertEqual(manifest["piper_engine_version"], "1.8.0")
            self.assertEqual(len(manifest["model_sha256"]), 64)
            self.assertTrue((root / "en_US-ljspeech-medium.onnx").is_file())
            self.assertEqual(fake_app.events.items[-1], ("voice_download_done", "en_US-ljspeech-medium"))

    def test_gui_voice_download_repairs_hash_mismatch_in_cached_pack(self):
        class FakeResponse:
            def __init__(self, content=b"", blocks=None): self.content=content; self.blocks=blocks or []
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def raise_for_status(self): return None
            def iter_content(self, chunk_size): yield from self.blocks
        import hashlib
        card=b"License: Public Domain\n\n## Training\nTrained from scratch.\n"
        good_model=b"n"*(10*1024*1024); good_config=b"{\"sample_rate\":22050}"*80
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); name="en_US-ljspeech-medium"
            (root/f"{name}.MODEL_CARD").write_bytes(card)
            (root/f"{name}.onnx").write_bytes(b"corrupt")
            (root/f"{name}.onnx.json").write_bytes(b"bad-config")
            (root/f"{name}.VOICE_MANIFEST.json").write_text(json.dumps({
                "revision":prepare_bundled_voice.VOICE_REVISION,"model_sha256":"0"*64,
                "config_sha256":"0"*64,"model_card_sha256":hashlib.sha256(card).hexdigest()
            }),encoding="utf-8")
            calls=[]
            def fake_get(url, **kwargs):
                calls.append(url)
                if url.endswith("/MODEL_CARD"): return FakeResponse(content=card)
                if url.endswith(".onnx.json"): return FakeResponse(blocks=[good_config])
                if url.endswith(".onnx"): return FakeResponse(blocks=[good_model])
                raise AssertionError(url)
            class Events:
                def __init__(self): self.items=[]
                def put(self,item): self.items.append(item)
            fake_app=app.StudioApp.__new__(app.StudioApp);fake_app.events=Events()
            with patch.object(app,"VOICE_DIR",root),patch.object(app.requests,"get",side_effect=fake_get):
                fake_app._voice_download_worker(name)
            self.assertEqual(len(calls),3)
            manifest=json.loads((root/f"{name}.VOICE_MANIFEST.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["model_sha256"],hashlib.sha256(good_model).hexdigest())
            self.assertEqual((root/f"{name}.onnx").read_bytes(),good_model)
            self.assertEqual(fake_app.events.items[-1],("voice_download_done",name))

    def test_release_voice_download_rejects_lessac_or_ryan_lineage(self):
        class FakeResponse:
            content = b"License: Public Domain\n\n## Training\nDerived from the Lessac voice.\n"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def raise_for_status(self): return None
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(prepare_bundled_voice, "OUT", root), \
                 patch.object(prepare_bundled_voice.requests, "get", return_value=FakeResponse()) as get:
                self.assertEqual(prepare_bundled_voice.main(), 1)
                self.assertEqual(get.call_count, 1, "must reject the model card before downloading the weights")
            self.assertFalse((root / "en_US-ljspeech-medium.onnx").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
