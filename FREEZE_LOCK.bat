@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run INSTALL_WINDOWS.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip freeze > requirements.lock.txt
echo Saved the exact working package versions to requirements.lock.txt
echo Use it later with: .venv\Scripts\python.exe -m pip install -r requirements.lock.txt
pause
