@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 studio_server.py
) else (
  python studio_server.py
)
if errorlevel 1 pause
