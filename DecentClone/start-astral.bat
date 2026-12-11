@echo off
"%~dp0..\venv312\Scripts\python.exe" "%~dp0launch_astral.py" %*
if errorlevel 1 pause
