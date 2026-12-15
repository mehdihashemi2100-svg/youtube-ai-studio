from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HyperFramesPackagingTests(unittest.TestCase):
    def test_windows_ci_runs_automatically_and_requires_real_runtime_smoke_tests(self):
        workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        for expected in (
            "workflow_dispatch:", "branches:", "- main", "- master",
            "prepare_bundled_voice.py", "Whisper word timestamps",
            "render --output", "unins000.exe",
            "YouTube-AI-Studio-Windows-x64",
            "YouTube-AI-Studio-Windows-failure-diagnostics",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, workflow)

    def test_runtime_package_has_exact_hyperframes_pin(self):
        package = json.loads((ROOT / "hyperframes-runtime" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(package["dependencies"]["hyperframes"], "0.9.92")
        self.assertEqual(package["dependencies"]["gsap"], "3.15.1")

    def test_private_runtime_preparation_is_pinned_and_local(self):
        script = (ROOT / "prepare_hyperframes_runtime.ps1").read_text(encoding="utf-8")
        for expected in ("24.22.3", "0.9.92", "browser ensure", "HYPERFRAMES_CACHE_DIR", "browser path", "RuntimeSmokeRoot", "Push-Location $RuntimeSmokeRoot", "HYPERFRAMES_NO_TELEMETRY", "ffprobe.exe", "ffmpeg-9.1-essentials_build.zip",
                         "NPM_DEPENDENCY_LICENSES.json", "runtime/ffmpeg/ffmpeg.exe", "gsap.min.js"):
            with self.subTest(expected=expected):
                self.assertIn(expected, script)
        self.assertIn("node-v$NodeVersion-win-x64.zip", script)
        self.assertIn("$FfmpegExpectedHash = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'", script)
        self.assertIn("FFMPEG_LICENSE_OUTPUT.txt", script)
        self.assertIn("FFMPEG_BUILD_CONFIGURATION.txt", script)

    def test_gsap_license_is_checked_before_bundling(self):
        script = (ROOT / "prepare_hyperframes_runtime.ps1").read_text(encoding="utf-8")
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        self.assertIn("$GsapInfo.license -notmatch 'no charge'", script)
        self.assertIn("$GsapInfo.license -notmatch 'no charge'", build)
        self.assertIn("gsap_license = $GsapInfo.license", script)
        self.assertIn("Official Node.js SHA256", script)
        self.assertIn("node-v$NodeVersion-win-x64.zip", script)

    def test_release_asset_is_published_even_when_actions_artifact_storage_is_full(self):
        workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        self.assertIn("contents: write", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("gh release upload", workflow)
        self.assertIn("Mehdi_YouTubeAIStudio_Setup_v$version.exe", workflow)
        self.assertIn("BUILD_MANIFEST.txt", workflow)
        self.assertIn("continue-on-error: true", workflow)
        self.assertIn("paths-ignore:", workflow)
        self.assertIn("RELEASE_STATUS_FA.txt", workflow)

    def test_hyperframes_license_is_preserved_when_npm_tarball_omits_it(self):
        license_path = ROOT / "third_party_licenses" / "HyperFrames-0.9.92-LICENSE.txt"
        self.assertTrue(license_path.is_file())
        license_text = license_path.read_text(encoding="utf-8")
        self.assertIn("Apache License", license_text)
        self.assertIn("Version 2.0, January 2004", license_text)
        self.assertIn("Copyright 2026 HeyGen, Inc.", license_text)
        script = (ROOT / "prepare_hyperframes_runtime.ps1").read_text(encoding="utf-8")
        self.assertIn("third_party_licenses\\HyperFrames-0.9.92-LICENSE.txt", script)
        self.assertIn("matching upstream source tag", script)

    def test_pyinstaller_spec_bundles_the_faceless_explainer_skill_adapter(self):
        spec = (ROOT / "YouTubeAIStudio.spec").read_text(encoding="utf-8")
        skill_file = ROOT / "skills" / "hyperframes_faceless_explainer" / "PROMPT_DIRECTIVE.txt"
        self.assertTrue(skill_file.is_file())
        self.assertIn("'skills'", spec)
        self.assertIn("'animation_skill'", spec)

    def test_pyinstaller_spec_requires_and_bundles_private_runtime(self):
        spec = (ROOT / "YouTubeAIStudio.spec").read_text(encoding="utf-8")
        self.assertIn("runtime_root = root / 'runtime'", spec)
        self.assertIn("hyperframes.mjs", spec)
        self.assertIn("runtime_root / 'hyperframes-licenses' / 'hyperframes-LICENSE'", spec)
        self.assertNotIn("runtime_root / 'hyperframes' / 'node_modules' / 'hyperframes' / 'LICENSE'", spec)
        self.assertIn("gsap.min.js", spec)
        self.assertIn("chrome-headless-shell.exe", spec)
        self.assertIn("Path('runtime') / relative.parent", spec)

    def test_windows_build_smoke_tests_hyperframes_before_and_after_packaging(self):
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        self.assertIn("HyperFrames runtime smoke test passed", build)
        self.assertIn("hyperframes runtime smoke test passed", build.lower())
        self.assertIn("Verify the bundled HyperFrames engine renders without system Node or Chrome", workflow)
        self.assertIn("HYPERFRAMES_NO_TELEMETRY", workflow)
        self.assertIn("the bundled hyperframes renderer failed after pyinstaller packaging", workflow.lower())


    def test_inno_setup_detection_prefers_installed_compiler_over_chocolatey_shim(self):
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        candidates_index = build.index("$Candidates = @(", build.index("[7/8] Finding Inno Setup compiler"))
        command_index = build.index("$Command = Get-Command ISCC.exe", candidates_index)
        self.assertLess(candidates_index, command_index)
        self.assertIn("Chocolatey", build)
        self.assertIn("$Command.Source -notmatch '[\\\\/]Chocolatey[\\\\/]bin[\\\\/]'", build)
        self.assertIn("Get-Item -LiteralPath $Compiler", build)

    def test_inno_setup_version_comes_from_registry_or_chocolatey_not_zero_file_version(self):
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        self.assertIn("DisplayVersion", build)
        self.assertIn("HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*", build)
        self.assertIn("choco list --exact --limit-output innosetup", build)
        self.assertIn("$FileVersion -ne '0.0.0.0'", build)
        self.assertIn("installed version detected:", build)

    def test_inno_setup_version_and_output_name_are_driven_by_release_version(self):
        iss = (ROOT / "INSTALLER_SETUP.iss").read_text(encoding="utf-8")
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
        self.assertIn("#ifndef MyAppVersion", iss)
        self.assertIn("OutputBaseFilename=Mehdi_YouTubeAIStudio_Setup_v{#MyAppVersion}", iss)
        self.assertIn('"/DMyAppVersion=$Version"', build)
        self.assertIn(f"Mehdi_YouTubeAIStudio_Setup_v$Version.exe", build)
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")


    def test_cli_invocation_matches_current_hyperframes_render_and_doctor_commands(self):
        engine = (ROOT / "hyperframes_engine.py").read_text(encoding="utf-8")
        build = (ROOT / "BUILD_WINDOWS_APP.ps1").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        self.assertIn('"render", "--output", str(partial)', engine)
        self.assertNotIn('"render", "-c", "index.html"', engine)
        self.assertIn("doctor --json", build)
        self.assertIn("$HfCli render --output", build)
        self.assertNotIn("$HfCli check", build)
        self.assertIn("doctor --json", workflow)
        self.assertIn("$checks = @($doctor.checks)", workflow)
        self.assertIn("$check.ok", workflow)
        self.assertNotIn("$doctor.ok", workflow)
        self.assertIn("$cli render --output", workflow)
        self.assertIn("HYPERFRAMES_FFPROBE_PATH", workflow)
        self.assertNotIn("$cli check", workflow)
        self.assertNotIn("render -c 'index.html'", workflow)

    def test_app_prefers_private_shared_ffmpeg_binary(self):
        import tempfile
        from unittest import mock
        import app
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ffmpeg = root / "runtime" / "ffmpeg" / "ffmpeg.exe"
            ffmpeg.parent.mkdir(parents=True)
            ffmpeg.write_bytes(b"test")
            with mock.patch.object(app, "RESOURCE_DIR", root), mock.patch.object(app, "APP_DIR", root):
                self.assertEqual(app.get_ffmpeg(), str(ffmpeg))

    def test_update_and_telemetry_checks_are_disabled_in_app_worker(self):
        engine = (ROOT / "hyperframes_engine.py").read_text(encoding="utf-8")
        self.assertIn('env["HYPERFRAMES_NO_UPDATE_CHECK"] = "1"', engine)
        self.assertIn('env["HYPERFRAMES_NO_TELEMETRY"] = "1"', engine)
        self.assertIn('env["HYPERFRAMES_SKIP_SKILLS"] = "1"', engine)
        self.assertIn('env["HYPERFRAMES_FFMPEG_PATH"]', engine)
        self.assertIn('env["HYPERFRAMES_FFPROBE_PATH"]', engine)
        self.assertIn('env["HYPERFRAMES_CACHE_DIR"]', engine)


if __name__ == "__main__":
    unittest.main(verbosity=2)
