@echo off
chcp 65001 >nul
echo ============================================================
echo Astra / Orbbec 深度设备
echo 正常结果应包含：ORBBEC Depth Sensor、Status: Started。
echo Driver Name 通常显示为 oemXX.inf，编号因电脑而异。
echo ============================================================
pnputil /enum-devices /connected /class Orbbec
echo.
echo ============================================================
echo 已安装的 Orbbec 驱动包
echo 正常结果应包含：Original Name: obdrv4.inf、Provider Name: Orbbec。
echo ============================================================
pnputil /enum-drivers | findstr /i /c:"obdrv4.inf" /c:"Orbbec"
echo.
echo 如果没有找到设备：请安装 installers\SensorDriver_V4.3.0.22.exe，
echo 安装完成后重新插拔相机，再运行本脚本。
pause
