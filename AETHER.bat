@echo off
title AETHER
cd /d "%~dp0"
python -B app\server.py %*
if errorlevel 1 pause
