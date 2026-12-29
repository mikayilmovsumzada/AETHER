@echo off
title AETHER - Gemma
cd /d "%~dp0"
python -c "import sys; sys.exit(sys.version_info < (3, 13))" >nul 2>nul
if errorlevel 1 (
  echo Python 3.13 tapilmadi. Endirin: https://www.python.org/downloads/
  echo Qurarken "Add python.exe to PATH" secin, sonra bu fayli yeniden acin.
) else (
  python -B app\brain_setup.py %*
)
echo.
pause
