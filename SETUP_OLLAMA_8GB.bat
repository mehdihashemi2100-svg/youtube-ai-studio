@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo Pulling Qwen3 4B - Apache-2.0 for the 8 GB PC. This model uses more RAM; the GTX 660 Ti will use CPU inference for Ollama.
if not defined OLLAMA_MODELS (
  if not exist "OllamaModels" mkdir "OllamaModels"
  setx OLLAMA_MODELS "%CD%\OllamaModels" >nul
  echo OLLAMA_MODELS was not set. It is now set to %CD%\OllamaModels.
  echo Quit Ollama from the system tray, start it again, then run this setup file once more.
  pause
  exit /b 0
)
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed or is not in PATH. Install it first from https://ollama.com/download/windows
  pause
  exit /b 1
)
ollama pull qwen3:4b
if errorlevel 1 (
  echo Model download failed. Check internet connection and free disk space.
  pause
  exit /b 1
)
echo.
echo Done. On the 8 GB PC, set Local text model to qwen3:4b in the app.
echo On the 4 GB PC, keep qwen3:1.7b.
pause
