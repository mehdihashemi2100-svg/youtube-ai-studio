import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dependency_setup as ds


class DependencySetupTests(unittest.TestCase):
    def test_ram_and_free_memory_select_qwen3_model(self):
        self.assertEqual(ds.recommended_model(4.0, 2.0), 'qwen3:1.7b')
        self.assertEqual(ds.recommended_model(4.0, 1.0), 'qwen3:1.7b')
        self.assertEqual(ds.recommended_model(8.0, 4.8), 'qwen3:4b')
        self.assertEqual(ds.recommended_model(8.0, 3.6), 'qwen3:1.7b')
        self.assertEqual(ds.recommended_model(None, None), 'qwen3:1.7b')
        self.assertIn(ds.recommended_model(4.0, 1.0), {'qwen3:1.7b', 'qwen3:4b'})
        self.assertFalse(ds.has_known_noncommercial_qwen_license('qwen3:1.7b'))
        self.assertFalse(ds.has_known_noncommercial_qwen_license('qwen3:4b'))
        self.assertTrue(ds.has_known_noncommercial_qwen_license('qwen2.5:3b'))
        self.assertTrue(ds.has_known_noncommercial_qwen_license('qwen2.5:3b-instruct'))
        self.assertFalse(ds.has_known_noncommercial_qwen_license('qwen2.5:1.5b'))

    def test_only_the_two_supported_qwen3_models_are_accepted(self):
        cache_dir = Path(tempfile.gettempdir())
        with mock.patch.object(ds.os, 'name', 'nt'):
            with self.assertRaises(ValueError):
                ds.prepare_local_ai('qwen3:0.6b', cache_dir)
            with self.assertRaises(ValueError):
                ds.prepare_local_ai('qwen3:8b', cache_dir)

    def test_existing_ollama_and_model_are_reused_without_reinstall(self):
        with mock.patch.object(ds.os, 'name', 'nt'), \
             mock.patch.object(ds, 'api_available', return_value=True), \
             mock.patch.object(ds, 'find_ollama_executable', return_value=None), \
             mock.patch.object(ds, 'installed_models', return_value={'qwen3:1.7b'}), \
             mock.patch.object(ds, '_download_official_installer') as download, \
             mock.patch.object(ds.subprocess, 'run') as install:
            result = ds.prepare_local_ai('qwen3:1.7b', tempfile.gettempdir())
        self.assertTrue(result['model_ready'])
        self.assertFalse(result['ollama_installed_now'])
        download.assert_not_called()
        install.assert_not_called()

    def test_existing_install_pulls_only_missing_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'ollama.exe'; exe.write_bytes(b'fake')
            calls = []
            with mock.patch.object(ds.os, 'name', 'nt'), \
                 mock.patch.object(ds, 'api_available', side_effect=[False, False]), \
                 mock.patch.object(ds, 'find_ollama_executable', return_value=exe), \
                 mock.patch.object(ds, '_start_ollama') as start, \
                 mock.patch.object(ds, 'installed_models', side_effect=[set(), {'qwen3:4b'}, {'qwen3:4b'}]), \
                 mock.patch.object(ds, '_pull_model', side_effect=lambda model, progress: calls.append(model)), \
                 mock.patch.object(ds, '_download_official_installer') as download:
                result = ds.prepare_local_ai('qwen3:4b', tmp)
            start.assert_called_once()
            download.assert_not_called()
            self.assertEqual(calls, ['qwen3:4b'])
            self.assertTrue(result['model_ready'])


if __name__ == '__main__':
    unittest.main()
