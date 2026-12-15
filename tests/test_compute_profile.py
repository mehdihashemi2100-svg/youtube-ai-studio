import unittest
from unittest.mock import patch
from app import compute_profile, recommended_local_model

class ComputeProfileTests(unittest.TestCase):
    @patch('app.os.cpu_count', return_value=12)
    @patch('app.memory_status_gb', return_value=(4.0, 2.2))
    def test_4gb_uses_small_context_and_caps_threads(self, *_):
        p=compute_profile('qwen3:1.7b'); self.assertEqual(p['num_ctx'],2048); self.assertLessEqual(p['num_thread'],3)
    @patch('app.os.cpu_count', return_value=12)
    @patch('app.memory_status_gb', return_value=(8.0, 5.2))
    def test_8gb_uses_safe_context_for_qwen3_4b(self, *_):
        p=compute_profile('qwen3:4b'); self.assertEqual(p['num_ctx'],4096); self.assertLessEqual(p['num_thread'],6)

    @patch('app.os.cpu_count', return_value=12)
    @patch('app.memory_status_gb', return_value=(8.0, 5.8))
    def test_8gb_4b_context_expands_only_with_more_free_ram(self, *_):
        p=compute_profile('qwen3:4b'); self.assertEqual(p['num_ctx'],8192)

    @patch('app.memory_status_gb', return_value=(4.0, 2.0))
    def test_auto_selects_qwen3_17b_on_4gb(self, *_):
        self.assertEqual(recommended_local_model(), 'qwen3:1.7b')

    @patch('app.memory_status_gb', return_value=(4.0, 1.1))
    def test_low_free_memory_still_uses_only_supported_17b_model(self, *_):
        self.assertEqual(recommended_local_model(), 'qwen3:1.7b')

    @patch('app.memory_status_gb', return_value=(8.0, 4.7))
    def test_auto_selects_qwen3_4b_on_8gb_with_free_memory(self, *_):
        self.assertEqual(recommended_local_model(), 'qwen3:4b')

    @patch('app.memory_status_gb', return_value=(8.0, 3.9))
    def test_auto_uses_17b_on_8gb_under_memory_pressure(self, *_):
        self.assertEqual(recommended_local_model(), 'qwen3:1.7b')

if __name__=='__main__': unittest.main()
