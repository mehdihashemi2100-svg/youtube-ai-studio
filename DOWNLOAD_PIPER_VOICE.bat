@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist "temp" mkdir "temp"
set "TEMP=%CD%\temp"
set "TMP=%CD%\temp"
if not exist ".venv\Scripts\python.exe" (
  echo Please run INSTALL_WINDOWS.bat first.
  pause
  exit /b 1
)
rem Usage: DOWNLOAD_PIPER_VOICE.bat [voice-name] (default: en_US-ljspeech-medium)
set "VOICE=%~1"
if "%VOICE%"=="" set "VOICE=en_US-ljspeech-medium"
if not exist "voices" mkdir "voices"
echo Downloading Piper voice %VOICE% ...
".venv\Scripts\python.exe" -m piper.download_voices "%VOICE%" --data-dir voices
if errorlevel 1 (
  echo Voice download failed. Check your connection and the voice name, then try again.
  pause
  exit /b 1
)
for /f "tokens=1,2,3 delims=-" %%A in ("%VOICE%") do (
  for /f "tokens=1 delims=_" %%L in ("%%A") do set "LANG=%%L"
  set "LOCALE=%%A"
  set "SPEAKER=%%B"
  set "QUALITY=%%C"
)
echo Downloading the upstream MODEL_CARD so the exact voice licence record stays with the model...
curl.exe -L --fail --silent --show-error "https://huggingface.co/rhasspy/piper-voices/resolve/main/%LANG%/%LOCALE%/%SPEAKER%/%QUALITY%/MODEL_CARD" -o "voices\%VOICE%.MODEL_CARD"
if errorlevel 1 echo WARNING: MODEL_CARD download failed. Open the voice page and keep its official card manually.
echo.
echo Done. Enter %VOICE% in the app, tab 3.
echo LICENCE: check the exact MODEL_CARD and current Piper commercial-use list before publication.
echo Official list: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md
pause
