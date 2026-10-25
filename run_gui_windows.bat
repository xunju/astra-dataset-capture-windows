@echo off
cd /d %~dp0
python capture_gui.py --config config.yaml
pause
