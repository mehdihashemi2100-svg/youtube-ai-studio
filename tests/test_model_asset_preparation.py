from __future__ import annotations
import hashlib, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import prepare_whisper_model

class WhisperAssetPreparationTests(unittest.TestCase):
    def test_model_files_and_permissive_license_are_manifested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); target=root/"assets"/"whisper_tiny_en"
            files={"config.json":b"{}","model.bin":b"model weights bytes enough","tokenizer.json":b"{}","vocabulary.txt":b"hello\nworld\n"}
            def fake_snapshot_download(**kwargs):
                target.mkdir(parents=True,exist_ok=True)
                for name,data in files.items():(target/name).write_bytes(data)
                (target/"README.md").write_text("---\nlicense: mit\n---\nTiny model",encoding="utf-8")
                return str(target)
            with mock.patch.object(prepare_whisper_model,"ROOT",root), mock.patch.object(prepare_whisper_model,"TARGET",target), mock.patch.object(prepare_whisper_model,"snapshot_download",side_effect=fake_snapshot_download) as mocked_download:
                result=prepare_whisper_model.prepare()
            self.assertEqual(mocked_download.call_args.kwargs["revision"],prepare_whisper_model.REVISION)
            self.assertEqual(result["repository"],"Systran/faster-whisper-tiny.en")
            self.assertEqual(result["revision"],prepare_whisper_model.REVISION)
            self.assertTrue(result["model_card_sha256"])
            for name,data in files.items(): self.assertEqual(result["files"][name],hashlib.sha256(data).hexdigest())
            self.assertTrue((target/"BUNDLE_MANIFEST.json").is_file())

    def test_unknown_model_license_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); target=root/"assets"/"whisper_tiny_en"
            files={"config.json":b"{}","model.bin":b"model weights bytes enough","tokenizer.json":b"{}","vocabulary.txt":b"hello\n"}
            def fake_snapshot_download(**kwargs):
                target.mkdir(parents=True,exist_ok=True)
                for name,data in files.items():(target/name).write_bytes(data)
                (target/"README.md").write_text("No licence metadata",encoding="utf-8")
                return str(target)
            with mock.patch.object(prepare_whisper_model,"ROOT",root), mock.patch.object(prepare_whisper_model,"TARGET",target), mock.patch.object(prepare_whisper_model,"snapshot_download",side_effect=fake_snapshot_download):
                with self.assertRaisesRegex(RuntimeError,"does not declare an approved permissive licence"):
                    prepare_whisper_model.prepare()

if __name__=="__main__": unittest.main(verbosity=2)
