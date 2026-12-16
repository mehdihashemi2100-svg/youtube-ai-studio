"""Run the complete suite in stable groups.

The FFmpeg/OpenCV documentary integration cases each run in a fresh child process;
this prevents long-lived native multimedia state from accumulating between renders.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "tests"
RENDER_TESTS = (
    "test_kokoro_failure_falls_back_to_piper_when_enabled",
    "test_kokoro_failure_does_not_use_piper_when_backup_is_disabled",
    "test_selected_piper_primary_does_not_route_through_kokoro",
    "test_full_render_in_a_path_with_spaces_and_persian_letters",
    "test_render_without_music_and_cancel",
    "test_unused_second_download_does_not_satisfy_two_source_rule",
    "test_scene_without_footage_is_a_clear_error",
    "test_run_cmd_reports_timeouts_and_failures",
)


def _walk(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _walk(item)
        else:
            yield item


def run_non_render(verbose: bool) -> bool:
    sys.path.insert(0, str(TESTS))
    discovered = unittest.TestLoader().discover("tests", pattern="test_*.py")
    cases = [case for case in _walk(discovered) if case.__class__.__module__ != "test_render_integration"]
    suite = unittest.TestSuite(cases)
    result = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(suite)
    print(f"UNIT_AND_STANDALONE_2D: {result.testsRun} tests; failures={len(result.failures)}; errors={len(result.errors)}", flush=True)
    return result.wasSuccessful()


def run_one_render(name: str, verbose: bool) -> bool:
    sys.path.insert(0, str(TESTS))
    from test_render_integration import RenderIntegrationTests

    if name not in RENDER_TESTS:
        raise SystemExit(f"Unknown render integration test: {name}")
    suite = unittest.TestSuite([RenderIntegrationTests(name)])
    result = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(suite)
    print(f"DOCUMENTARY_RENDER_TEST: {name}: {'PASS' if result.wasSuccessful() else 'FAIL'}", flush=True)
    return result.wasSuccessful()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one isolated test group for CI stability.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--render-test", choices=RENDER_TESTS)
    group.add_argument("--unit-and-2d-only", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.render_test:
        return 0 if run_one_render(args.render_test, args.verbose) else 1
    return 0 if run_non_render(args.verbose) else 1


if __name__ == "__main__":
    raise SystemExit(main())
