@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Google Antigravity 10 Demos Hub at http://127.0.0.1:8788/
start "" "http://127.0.0.1:8788/"
python server.py 8788
pause
