@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
python -B build.py
if errorlevel 1 (
  echo.
  echo Xəta baş verdi, xəritə yenilənmədi.
  pause
  exit /b 1
)
start "" "%~dp0index.html"
