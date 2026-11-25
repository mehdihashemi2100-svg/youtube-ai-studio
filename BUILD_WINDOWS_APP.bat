@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Build venv is missing. Run the developer environment setup first.
  if not defined CI pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0BUILD_WINDOWS_APP.ps1"
if errorlevel 1 (
  echo Windows build failed. Do not distribute a partial package.
  if not defined CI pause
  exit /b 1
)
if not defined CI pause
exit /b 0
