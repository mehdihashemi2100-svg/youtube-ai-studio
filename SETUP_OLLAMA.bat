@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo YouTube AI Studio - small local text model
echo ================================================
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
  echo Ollama is not installed.
  echo Install it from https://ollama.com/download/windows and then run this file again.
  pause
  exit /b 1
)
if defined OLLAMA_MODELS echo OLLAMA_MODELS is set - if you changed it recently, quit Ollama from the tray icon and start it again BEFORE pulling the model.
echo Pulling Qwen3 1.7B - the small Apache-2.0 model for low-memory PCs...
ollama pull qwen3:1.7b
if errorlevel 1 (
  echo Model download failed. Make sure the Ollama app is running, then check your Internet connection and disk space.
  pause
  exit /b 1
)
echo Text model ready.
pause
