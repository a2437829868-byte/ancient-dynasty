@echo off
cd /d "%~dp0"
python -m dynasty.alpha
if errorlevel 1 pause
