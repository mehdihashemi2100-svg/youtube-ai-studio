@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Run INSTALL_WINDOWS.bat first.
  pause
  exit /b 1
)
"%PY%" run_ci_tests.py --unit-and-2d-only --verbose
if errorlevel 1 goto failed
for %%T in (test_full_render_in_a_path_with_spaces_and_persian_letters test_render_without_music_and_cancel test_unused_second_download_does_not_satisfy_two_source_rule test_scene_without_footage_is_a_clear_error test_run_cmd_reports_timeouts_and_failures) do (
  "%PY%" run_ci_tests.py --render-test %%T --verbose
  if errorlevel 1 goto failed
)
echo All release candidate test groups passed.
pause
exit /b 0
:failed
echo A test group failed. See the output above.
pause
exit /b 1
