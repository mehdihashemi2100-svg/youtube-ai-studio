import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

import dependency_setup as ds


class FakePullResponse:
    def __init__(self, events):
        self.events = events

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self):
        return None

    def iter_lines(self, chunk_size=512, decode_unicode=False):
        self.chunk_size = chunk_size
        self.decode_unicode = decode_unicode
        for event in self.events:
            yield json.dumps(event).encode("utf-8")


class DependencySetupTests(unittest.TestCase):
    def test_pull_stream_reports_layer_progress_and_speed(self):
        response = FakePullResponse([
            {"status": "pulling", "digest": "layer-a", "completed": 5 * 1024**2, "total": 10 * 1024**2},
            {"status": "pulling", "digest": "layer-a", "completed": 8 * 1024**2, "total": 10 * 1024**2},
            {"status": "success"},
        ])
        progress = []
        with mock.patch.object(ds.requests, "post", return_value=response):
            ds._pull_model("qwen3:1.7b", progress.append)
        self.assertEqual(response.chunk_size, 1024)
        self.assertTrue(any("80.0%" in item for item in progress))
        self.assertTrue(any("MB/s" in item for item in progress))

    def test_pull_retries_when_same_progress_is_reported_without_new_bytes(self):
        stalled = FakePullResponse([
            {"status": "pulling", "digest": "layer-a", "completed": 4 * 1024**2, "total": 10 * 1024**2},
            {"status": "pulling", "digest": "layer-a", "completed": 4 * 1024**2, "total": 10 * 1024**2},
        ])
        completed = FakePullResponse([{"status": "success"}])
        progress = []
        with (
            mock.patch.object(ds.requests, "post", side_effect=[stalled, completed]) as post,
            mock.patch.object(ds.time, "sleep"),
        ):
            ds._pull_model("qwen3:1.7b", progress.append, stall_timeout_seconds=0.000001)
        self.assertEqual(post.call_count, 2)
        self.assertTrue(any("تلاش مجدد 2 از 3" in item for item in progress))

    def test_registry_probe_reports_reachable_auth_challenge(self):
        response = mock.Mock(status_code=401)
        progress = []
        with mock.patch.object(ds.requests, "get", return_value=response):
            ds._probe_ollama_registry(progress.append)
        self.assertTrue(any("HTTP 401" in item and "رجیستری" in item for item in progress))

    def test_registry_probe_is_advisory_when_dns_or_proxy_fails(self):
        progress = []
        with mock.patch.object(ds.requests, "get", side_effect=requests.ConnectionError("DNS error")):
            ds._probe_ollama_registry(progress.append)
        self.assertTrue(any("از طریق Ollama محلی امتحان می‌شود" in item for item in progress))

    def test_pull_retries_a_stream_closed_before_final_success(self):
        partial = FakePullResponse([
            {"status": "pulling", "digest": "layer-a", "completed": 4 * 1024**2, "total": 10 * 1024**2}
        ])
        completed = FakePullResponse([{"status": "success"}])
        progress = []
        with mock.patch.object(ds.requests, "post", side_effect=[partial, completed]) as post, \
             mock.patch.object(ds.time, "sleep"):
            ds._pull_model("qwen3:1.7b", progress.append)
        self.assertEqual(post.call_count, 2)
        self.assertTrue(any("تلاش مجدد" in item for item in progress))

    def test_pull_retries_a_dropped_connection_and_reports_retry(self):
        response = FakePullResponse([{"status": "success"}])
        progress = []
        with mock.patch.object(ds.requests, "post",
                               side_effect=[requests.ConnectionError("connection reset"), response]) as post, \
             mock.patch.object(ds.time, "sleep"):
            ds._pull_model("qwen3:4b", progress.append)
        self.assertEqual(post.call_count, 2)
        self.assertTrue(any("تلاش مجدد" in item for item in progress))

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
