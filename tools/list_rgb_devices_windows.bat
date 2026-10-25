@echo off
cd /d "%~dp0"
cd ..
python tools\list_rgb_devices_windows.py
pause
