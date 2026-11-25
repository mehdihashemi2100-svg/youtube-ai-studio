@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist "temp" mkdir "temp"
if not exist "pip-cache" mkdir "pip-cache"
set "TEMP=%CD%\temp"
set "TMP=%CD%\temp"
set "PIP_CACHE_DIR=%CD%\pip-cache"
echo ================================================
echo YouTube AI Studio - DEVELOPER SOURCE ENVIRONMENT
echo ================================================
echo This script is ONLY for developers building from Python source.
echo End users must use the Setup installer; it contains a private Python runtime.
echo It does not install or replace the user's global Python.
echo ================================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher "py" was not found.
  echo Install Python 3.12 64-bit from https://www.python.org/downloads/windows/
  echo and tick "Add python.exe to PATH" and "py launcher".
  pause
  exit /b 1
)

rem --- Pick a SUPPORTED Python explicitly. 3.12 is preferred; 3.11 and 3.13 are accepted.
rem --- Never fall back to "py -3": that may be a brand-new Python for which onnxruntime (needed by Piper) has no wheel.
set "PYSEL="
for %%V in (3.12 3.11 3.13) do (
  if not defined PYSEL (
    py -%%V -c "import sys" >nul 2>nul && set "PYSEL=%%V"
  )
)
if not defined PYSEL (
  echo.
  echo No supported Python found. This app needs Python 3.12 - 3.11 and 3.13 also work.
  echo Installed Pythons:
  py -0p
  echo.
  echo Install Python 3.12 64-bit from https://www.python.org/downloads/windows/ and run this file again.
  pause
  exit /b 1
)
echo Using Python %PYSEL%

rem --- An old .venv built with an unsupported Python (for example 3.15) must be rebuilt.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo The existing .venv uses an unsupported Python. Rebuilding it...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  py -%PYSEL% -m venv ".venv"
)
if not exist ".venv\Scripts\python.exe" (
  echo Could not create the Python environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Package installation failed. Check your Internet connection and read the red error above.
  echo If it mentions onnxruntime: your Python version is not supported - install Python 3.12.
  pause
  exit /b 1
)
echo.
echo Verifying the installed packages...
".venv\Scripts\python.exe" -c "import requests, PIL, cv2, numpy, keyring, onnxruntime, piper, imageio_ffmpeg; print('All core packages import correctly.')"
if errorlevel 1 (
  echo A package was installed but does not import. Run CHECK_SETUP.bat and send the report to support.
  pause
  exit /b 1
)
echo.
echo Developer environment is ready.
echo For source testing only: run RUN_WINDOWS.bat.
echo End users must install the generated Setup.exe; do not run this script.
pause
