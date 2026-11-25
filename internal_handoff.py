"""Keep non-secret project continuity documents in a hidden local folder."""
from __future__ import annotations
import json, os, shutil, sys
from datetime import datetime, timezone
from pathlib import Path


def ensure_internal_handoff(resource_dir: Path, version: str) -> Path:
    base = (Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'YouTube AI Studio'
            if getattr(sys, 'frozen', False) else resource_dir)
    folder = base / '.studio_internal'
    folder.mkdir(parents=True, exist_ok=True)
    names = ('CLAUDE.md', 'HANDOFF_TO_CLAUDE_FA.txt', 'CHANGELOG_FA.txt',
             'PROJECT_ROADMAP_FA.txt', 'TEST_REPORT_FA.txt', 'ANIMATION_2D_MODE_SPEC_FA.txt',
             'SKILL_COMPARISON_FA.txt', 'RUNTIME_POLICY_FA.txt', 'THIRD_PARTY_NOTICES.txt',
             'MODEL_LICENSE_POLICY_FA.txt', 'START_HERE_FA.txt', 'README.md',
             'GIS_DATA_POLICY_FA.txt', 'WORD_TIMING_POLICY_FA.txt', 'RELEASE_STATUS_FA.txt')
    for name in names:
        src = resource_dir / name
        dst = folder / name
        if src.is_file() and (not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime):
            shutil.copy2(src, dst)

    # Distinguish a voice shipped inside the application from one the user later
    # downloaded into their profile; do not mislabel a user-installed voice as bundled.
    bundled_voice_root = resource_dir / 'voices'
    user_voice_root = base / 'voices'
    voice_bundled = bundled_voice_root.exists() and any(bundled_voice_root.glob('*.onnx'))
    voice_user_available = user_voice_root.exists() and any(user_voice_root.glob('*.onnx'))
    built_in_2d_ready = (resource_dir / 'animation_2d.py').is_file() or 'animation_2d' in sys.modules
    whisper_model_bundled = (resource_dir / 'assets' / 'whisper_tiny_en' / 'model.bin').is_file()
    gis_dataset_bundled = (resource_dir / 'assets' / 'naturalearth_countries_110m.geojson').is_file()
    state = {
        'app_version': version,
        'updated_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'release_candidate_pending_windows_validation',
        'windows_installer_validated': False,
        'voice_model_bundled': bool(voice_bundled),
        'built_in_2d_renderer_available': bool(built_in_2d_ready),
        'standard_documentary_mode': 'real_footage_only',
        'automatic_generated_inserts': False,
        'full_2d_animation_mode': 'built_in_renderer_implemented_linux_tested_windows_pending' if built_in_2d_ready else 'not_implemented',
        'python_private_runtime_packaging_configured': True,
        'private_python_behavior': 'PyInstaller one-folder bundles its own runtime; no system-wide Python install or replacement.',
        'verified_tests': {
            'unit_and_standalone_2d': 127,
            'documentary_ffmpeg_integration': 5,
            'total_unique': 132,
            'execution_groups': 6,
            'single_command_full_suite': False
        },
        'windows_validation': 'pending_real_windows_build_install_launch_uninstall_test',
        'voice_model_status': ('bundled_and_present' if voice_bundled else
                               'available_in_user_profile_not_bundled' if voice_user_available else
                               'not_bundled_download_step_pending'),
        'voice_model_available_to_user': bool(voice_bundled or voice_user_available),
        'whisper_tiny_en_model_bundled': bool(whisper_model_bundled),
        'natural_earth_country_dataset_bundled': bool(gis_dataset_bundled),
        'word_timing_mode': 'optional_asr_word_timestamps_not_forced_alignment',
        'map_mode': 'natural_earth_country_polygons_when_bundled_illustrative_links',
        'ollama_qwen_status': 'first_run_online_setup_not_offline_bundled',
        'ollama_first_run_gui_setup_configured': True,
        'ollama_and_qwen_offline_bundled': False,
        'known_limitations': [
            'optional_whisper_word_timing_is_ASR_mapping_not_phoneme_forced_alignment',
            'map_links_are_illustrative_not_verified_transport_or_network_routes',
            '2D_is_stylised_vector_sketchbook_not_full_character_rigging_or_upstream_skill_clone',
            'claim_source_matching_is_heuristic_not_fact_verification',
            'real_user_PC_performance_not_benchmarked',
            'Windows_installer_requires_successful_Windows_CI_and_install_launch_uninstall_smoke_test'
        ],
        'notes': 'No API keys, credentials, personal files or renders belong here.'
    }
    (folder / 'PROJECT_STATE.json').write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    (folder / 'README_INTERNAL_FA.txt').write_text(
        'این پوشه برای تداوم پروژه با Claude و ChatGPT است. هیچ کلید API، رمز، توکن یا فایل شخصی در آن ذخیره نکنید.\n',
        encoding='utf-8')
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(folder), 0x2 | 0x4)
        except Exception:
            pass
    return folder
