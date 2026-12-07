@echo off
title Redis Write-Behind Sheets Worker
rem this file lives in scripts\windows: run from the repository root
cd /d "%~dp0..\.."
echo Starting Redis Write-Behind Sheets Worker...
".venv\Scripts\python.exe" sync_worker.py
pause
