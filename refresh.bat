@echo off
cd /d "%~dp0"
python refresh.py
start "" site\index.html
