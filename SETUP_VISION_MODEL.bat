@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo YouTube AI Studio - optional visual AI model
echo ================================================
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed. Install it first from https://ollama.com/download/windows
  pause
  exit /b 1
)
echo This model is optional. Recommended on the 8 GB PC only.
echo Download size is about 1.5 GB; it needs additional RAM while running.
ollama pull moondream:1.8b-v2-q2_K
if errorlevel 1 (
  echo Model download failed. Check your connection and disk space.
  pause
  exit /b 1
)
echo Vision model ready. Enable AI vision in the app when enough free RAM is available.
pause
