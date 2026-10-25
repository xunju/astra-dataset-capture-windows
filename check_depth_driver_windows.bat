@echo off
chcp 65001 >nul
echo ============================================================
echo Astra / Orbbec 深度设备
echo 同时检查 Unknown 类节点，避免漏掉未绑定驱动的深度设备。
echo 正常结果应包含：深度节点已绑定驱动、ProblemCode 为 0。
echo Driver Name 通常显示为 oemXX.inf，编号因电脑而异。
echo ============================================================
powershell -NoProfile -Command "$devices = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_2BC5' -or $_.FriendlyName -match 'Orbbec|Astra' }); if ($devices.Count -eq 0) { Write-Output 'No connected Orbbec/Astra device found.' }; foreach ($device in $devices) { $device | Format-List Status,Class,FriendlyName,InstanceId; Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName 'DEVPKEY_Device_HardwareIds','DEVPKEY_Device_CompatibleIds','DEVPKEY_Device_Parent','DEVPKEY_Device_Service','DEVPKEY_Device_DriverInfPath','DEVPKEY_Device_DriverVersion','DEVPKEY_Device_DriverProvider','DEVPKEY_Device_ProblemCode' -ErrorAction Continue | Format-List KeyName,Data }"
echo.
echo Orbbec 类设备（补充查询，不能代替上面的所有节点查询）：
pnputil /enum-devices /connected /class Orbbec
echo.
echo ============================================================
echo 已安装的 Orbbec 驱动包
echo 正常结果应包含：Original Name: obdrv4.inf、Provider Name: Orbbec。
echo ============================================================
pnputil /enum-drivers | findstr /i /c:"obdrv4.inf" /c:"Orbbec"
echo.
echo 若 Unknown / Code 28：请按 docs\troubleshooting.md 检查硬件 ID 和 INF。
echo 若驱动正常但深度全零：继续检查帧内容，Started 不代表有效测距。
pause
