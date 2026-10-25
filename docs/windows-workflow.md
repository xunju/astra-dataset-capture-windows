# Windows 上使用 Astra Pro Plus 的完整流程

适用范围是此项目使用过的 Orbbec Astra Pro Plus、Windows 10/11 x64、Python + OpenCV + OpenNI2。其他 Orbbec 型号不能直接套用 PID 或测试驱动。GUI 为本项目的 tkinter 程序，不是官方 OrbbecViewer。

## 1. 恢复文件并准备 Python

从[归档 Release](https://github.com/xunju/astra-dataset-capture-windows/releases/tag/archive-2026-10-25)下载完整 ZIP 和 `SHA256SUMS.txt`，按[恢复说明](archive-and-restore.md)校验并解压。建议放在 D/E 盘。完整 ZIP 含驱动、OpenNI 压缩包和已解压 Win64 运行库；源码克隆不含大安装包。

在项目根目录打开终端。可使用已有的 64 位 Python 3.10+；历史使用过 3.10 和 3.12，不能据此保证所有新版本兼容。若已有 Conda 且希望环境放在 D 盘，可自行执行：

```powershell
conda create --prefix D:\Python\envs\astra_capture python=3.10
conda activate D:\Python\envs\astra_capture
python -c "import struct,sys; print(sys.executable); print(struct.calcsize('P')*8)"
python -m pip install -r requirements.txt
```

应输出 64。启动 BAT 前先激活正确环境，它们调用 PATH 中的 `python`。Python 的 openni 包只是绑定，不含 Windows 原生 OpenNI2。Python 环境和下载可放非 C 盘，Windows DriverStore 与系统证书由 Windows 管理。

## 2. 安装官方驱动，先确认设备绑定

1. 关闭所有相机应用，暂时拔下相机。
2. 以管理员身份运行 `installers/SensorDriver_V4.3.0.22.exe`。
3. 按提示完成，再将相机直连 USB 接口并等待枚举。
4. 在 PowerShell 查询所有相关节点，避免只查 Orbbec 类遗漏 Unknown 设备：

```powershell
Get-PnpDevice -PresentOnly |
    Where-Object { $_.InstanceId -match 'VID_2BC5' -or $_.FriendlyName -match 'Orbbec|Astra' } |
    Format-Table Status,Class,FriendlyName,InstanceId -AutoSize
pnputil /enum-devices /problem
```

可双击 `check_depth_driver_windows.bat` 得到更完整的节点和驱动属性。历史本机 RGB 是 `VID_2BC5&PID_050F&MI_00` / usbvideo.inf，深度是 `VID_2BC5&PID_060F` / obdrv4.inf。设备名称、实例路径和 OEM 编号会变化。

验收的是深度节点实际绑定驱动、状态正常与问题代码 0。安装器返回 0、DriverStore 出现包、SDK 解压成功，都不能证明设备已绑定。若仍 Code 28，按[驱动排查](troubleshooting.md#驱动匹配与-pid060f)处理；不要直接重复安装。

Orbbec 官方将 Astra Pro Plus 列为需要 OpenNI 专用驱动的设备，见[官方环境配置](https://orbbec.github.io/OrbbecSDK/doc/tutorial/English/Environment_Configuration.html)。此程序走 OpenNI2；历史 C/C++ SDK v1 是额外诊断工具，并非采集依赖。

## 3. 配置 OpenNI2 Win64

```powershell
python setup_openni_windows.py
```

也可双击 `setup_openni_windows.bat`。脚本优先在 installers 找 ZIP，只解压 Win64-Release，自动将 libs 位置写入 config.yaml。指定外部包时：

```powershell
python setup_openni_windows.py --zip 'D:\Downloads\OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows.zip'
```

需要同时存在 `OpenNI2.dll` 和 `OpenNI2/Drivers/orbbec.dll`。归档配置使用相对路径，采集核心也会以脚本目录查找默认 Win64 libs。运行 setup 后写入的是本机绝对路径；移动项目后可重跑 setup。

## 4. 分两层验收深度，再核对 RGB

1. 双击 `open_niviewer_windows.bat`，检查深度/红外画面。
2. 完全退出 NiViewer，再双击 `check_camera_windows.bat`，或执行：

```powershell
python capture_dataset.py --mode check --config config.yaml
```

3. 同时检查数组形状、dtype 和有效比例。历史输出 `(480, 640), uint16`、`valid_ratio=0.000` 只代表收到全零帧，不能判为有效测距。
4. 一帧 `valid_ratio > 0` 是最低内容检查，还应观察连续帧与已知距离的物体，不能只凭数组存在就批量采集。
5. 双击 `list_rgb_devices_windows.bat`，逐个编号核对 Astra RGB；电脑可能自带摄像头，编号 0 和 1920×1080 都不能证明型号。

当前历史状态仍停在全零深度分支，见[全零深度排查](troubleshooting.md#全零深度帧)。不要让 NiViewer、Viewer 和采集 GUI 同时占用相机。

## 5. GUI 采集

双击 `run_gui_windows.bat`，或运行 `python capture_gui.py --config config.yaml`。

1. 设置输出目录、起始编号、数量和间隔。归档配置为 `dataset`、起始 1、20 组、10 秒；使用前确认编号未占用。
2. 设置 RGB 编号/后端、分辨率和 OpenNI 路径，点击“保存配置”。
3. 点击“打开相机/预览”，检查 RGB 和深度内容。
4. 点击“手动保存一组（S）”，或松开 S 保存一组。焦点在 Entry/Spinbox 输入框时不会触发；先点击预览或空白处。
5. 需要定时拍摄时点击“开始自动采集”；停止自动采集会保留预览，关闭相机会释放设备。

GUI 操作区较长，历史提示以 1920×1440 为基准；低分辨率/高缩放下可能显示不完整。

修改 RGB 编号、后端、分辨率、FPS 或 OpenNI 路径，需要关闭相机、保存配置、再打开。曝光、增益等可点“应用参数”发送给当前相机；点击“保存配置”才持久化。空值/null 代表不主动设置，不代表恢复出厂值。

## 6. RGB 参数与过曝处理

历史 DirectShow set() 成功且读回曝光变化，画面仍不变；切换 MSMF 后过曝明显改善。归档配置保留以下历史请求值：

```yaml
color:
  backend: msmf
  width: 1920
  height: 1080
  fps: 30
  fourcc: MJPG
  cv2_properties:
    auto_exposure: 0.25
    exposure: -6
    brightness: 0
    gain: 0
    gamma: 100
```

逐项调整并观察画面与读回值。不同后端自动曝光编码不通用；这里的 `0.25` 不保证在 MSMF 下关闭自动模式。请求低于 -6 的值仍读回 -6，原因未查明。此配置不是所有环境的最佳曝光。

项目没有图像反馈自动曝光算法，也没有“一键自动调参后锁定”；深度曝光、红外功率尚未在 GUI 暴露，对焦支持也未确认。

## 7. 输出验收与命令行

每组默认产生 `N_Color.jpg`、`N_Depth.png`、`N_DepthVis.jpg`、`N_Info.json`。Depth 为 uint16，配置为 depth_1_mm；值 0 为无效像素。RGB 与深度分辨率不同，程序不保证硬件同步、几何对齐或完成相机标定，不能直接按同一像素位置对应两张图。

```python
import cv2
import numpy as np
depth = cv2.imread('dataset/1_Depth.png', cv2.IMREAD_UNCHANGED)
assert depth is not None and depth.dtype == np.uint16
print(depth.shape, float(np.count_nonzero(depth) / depth.size))
```

查看器中深度 PNG 发黑不必然损坏，但全零不能作为有效测距。检查 Info 中的时间、参数和有效比例。`overwrite: false` 会阻止覆盖；继续拍摄请调整起始编号。程序仍可能保存全零帧，需要自行验收。

```powershell
# 预览
python capture_dataset.py --mode preview --config config.yaml
# 按配置采集
python capture_dataset.py --config config.yaml
# 临时指定起始编号、数量和间隔
python capture_dataset.py --config config.yaml --start-index 30 --count 100 --interval 10
```

## 8. 完成后

先关闭相机程序，再拔设备。保留原始深度 PNG 和 Info，伪彩图不能替代测距数据。整理归档不等于卸载系统驱动：删除项目不会撤销 DriverStore、证书信任或 Python 环境，且它们不在本次删除范围。
