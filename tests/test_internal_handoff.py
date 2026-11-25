import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import internal_handoff

class InternalHandoffTests(unittest.TestCase):
    def test_hidden_handoff_state_reflects_voice_and_footage_only_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'resources'
            (root / 'voices').mkdir(parents=True)
            (root / 'voices' / 'en_US-ljspeech-medium.onnx').write_bytes(b'voice')
            (root / 'animation_2d.py').write_text('# built-in renderer', encoding='utf-8')
            for name in ('CLAUDE.md', 'HANDOFF_TO_CLAUDE_FA.txt', 'CHANGELOG_FA.txt',
                         'PROJECT_ROADMAP_FA.txt', 'TEST_REPORT_FA.txt', 'ANIMATION_2D_MODE_SPEC_FA.txt',
                         'SKILL_COMPARISON_FA.txt', 'RUNTIME_POLICY_FA.txt', 'THIRD_PARTY_NOTICES.txt',
                         'MODEL_LICENSE_POLICY_FA.txt', 'START_HERE_FA.txt', 'README.md'):
                (root / name).write_text('handoff', encoding='utf-8')
            with mock.patch.object(internal_handoff.sys, 'frozen', False, create=True):
                folder = internal_handoff.ensure_internal_handoff(root, '1.1.0')
            state = json.loads((folder / 'PROJECT_STATE.json').read_text(encoding='utf-8'))
            self.assertTrue(state['voice_model_bundled'])
            self.assertTrue(state['built_in_2d_renderer_available'])
            self.assertEqual(state['standard_documentary_mode'], 'real_footage_only')
            self.assertFalse(state['automatic_generated_inserts'])
            self.assertEqual(state['full_2d_animation_mode'], 'built_in_renderer_implemented_linux_tested_windows_pending')
            self.assertFalse(state['windows_installer_validated'])
            self.assertTrue(state['python_private_runtime_packaging_configured'])
            self.assertEqual(state['verified_tests']['total_unique'], 132)
            self.assertFalse(state['ollama_and_qwen_offline_bundled'])
            self.assertTrue((folder / 'README_INTERNAL_FA.txt').is_file())

    def test_user_downloaded_voice_is_not_misreported_as_installer_bundled(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'resources'
            (root / 'voices').mkdir(parents=True)
            profile = Path(tmp) / 'profile'
            user_data = profile / 'YouTube AI Studio'
            (user_data / 'voices').mkdir(parents=True)
            (user_data / 'voices' / 'en_US-ljspeech-medium.onnx').write_bytes(b'user-voice')
            for name in ('CLAUDE.md', 'HANDOFF_TO_CLAUDE_FA.txt', 'CHANGELOG_FA.txt',
                         'PROJECT_ROADMAP_FA.txt', 'TEST_REPORT_FA.txt', 'ANIMATION_2D_MODE_SPEC_FA.txt',
                         'SKILL_COMPARISON_FA.txt', 'RUNTIME_POLICY_FA.txt', 'THIRD_PARTY_NOTICES.txt',
                         'MODEL_LICENSE_POLICY_FA.txt', 'START_HERE_FA.txt', 'README.md'):
                (root / name).write_text('handoff', encoding='utf-8')
            with mock.patch.object(internal_handoff.sys, 'frozen', True, create=True), \
                 mock.patch.dict(os.environ, {'LOCALAPPDATA': str(profile)}):
                folder = internal_handoff.ensure_internal_handoff(root, '1.1.0')
            state = json.loads((folder / 'PROJECT_STATE.json').read_text(encoding='utf-8'))
            self.assertFalse(state['voice_model_bundled'])
            self.assertTrue(state['voice_model_available_to_user'])
            self.assertEqual(state['voice_model_status'], 'available_in_user_profile_not_bundled')

if __name__ == '__main__':
    unittest.main()
