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
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
