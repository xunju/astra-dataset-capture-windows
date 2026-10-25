@echo off
chcp 65001 >nul
cd /d %~dp0
python capture_dataset.py --config config.yaml
pause
