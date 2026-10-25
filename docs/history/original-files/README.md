# Astra Pro Plus RGB-D 数据集采集工具

本项目用于在 Windows 上采集 **Orbbec Astra Pro Plus** 的 RGB 彩色图和深度图：

- RGB：通过 Windows UVC/OpenCV 读取
- Depth：通过 Orbbec OpenNI2 读取
- 支持 GUI 实时预览、按 `S` 手动拍摄和定时自动拍摄
- 保存 RGB、16-bit 深度图、深度伪彩图和采集信息

> 推荐环境：Windows 10/11 64 位、64 位 Python、显示器分辨率以 1920×1440 为基准。分辨率较低时，GUI 操作区可能显示不完整。

---

## 0. 第一次使用：安装 Release、驱动并识别深度相机

### 0.1 解压项目 Release

下载项目 Release 压缩包后，先完整解压，再运行其中的脚本。不要直接在压缩包预览窗口中启动程序。

解压后的关键结构应为：

```text
astra_dataset_capture/
  installers/
    SensorDriver_V4.3.0.22.exe
    OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows.zip
  capture_gui.py
  capture_dataset.py
  config.yaml
  requirements.txt
  setup_openni_windows.bat
  check_depth_driver_windows.bat
  check_camera_windows.bat
  run_gui_windows.bat
```

`SensorDriver_V4.3.0.22.exe` 是 Windows 深度设备驱动安装程序；OpenNI 包中的 `Win64-Release` 是程序运行库目录，**不是另一个需要双击安装的软件**。

### 0.2 安装 Orbbec 深度相机驱动

首次使用时：

1. 暂时拔下 Astra 相机。
2. 右键 `installers/SensorDriver_V4.3.0.22.exe`，选择“以管理员身份运行”。
3. 按安装程序提示完成安装。
4. 重新插入 Astra，尽量直接连接电脑 USB 接口，不要先接无源 USB 集线器。
5. 等待 Windows 完成设备配置；如果驱动没有立即生效，重新插拔相机或重启电脑。

如果设备管理器已经正常显示深度设备，则不需要重复安装驱动。

### 0.3 识别 RGB 和深度设备

Astra Pro Plus 在 Windows 中通常表现为多个设备，这是正常现象：

| 功能 | 正常名称 | 典型硬件 ID/驱动 |
|---|---|---|
| RGB 彩色相机 | `USB Camera` | `VID_2BC5&PID_050F`，微软 `usbvideo.inf` |
| 深度相机 | `ORBBEC Depth Sensor` | `VID_2BC5&PID_060F`，Orbbec `obdrv4.inf` |
| USB 组合设备 | `USB Composite Device` | Windows `usb.inf` |

最简单的检查方法是双击：

```text
check_depth_driver_windows.bat
```

正常结果应满足：

```text
Device Description: ORBBEC Depth Sensor
Class Name: Orbbec
Status: Started
```

设备实际使用的驱动名称可能显示为 `oem10.inf`、`oem49.inf` 等；OEM 编号由当前电脑分配，并不固定。在已安装驱动包信息中应能看到：

```text
Original Name: obdrv4.inf
Provider Name: Orbbec
Driver Version: 4.3.0.22
```

也可以打开“设备管理器”检查：

- “相机”下面应有 `USB Camera`。
- 应出现“Orbbec”分类，下面有 `ORBBEC Depth Sensor`。
- 深度设备图标不应有黄色感叹号，设备状态应为“这个设备运转正常”。

如果只有 `USB Camera` 而没有 `ORBBEC Depth Sensor`，说明 RGB 已识别，但深度驱动尚未正确安装。重新运行驱动安装程序，再重新插拔相机。

### 0.4 可能遇到的问题：PID_060F 驱动无法匹配

#### 问题表现

本机安装官方 `SensorDriver_V4.3.0.22.exe` 后，RGB 相机可以正常显示为 `USB Camera`，但深度设备没有正确绑定官方驱动，OpenNI2 因而无法正常使用深度相机。

检查硬件 ID 后发现，本机的深度设备实际枚举为：

```text
USB\VID_2BC5&PID_060F
```

官方 4.3.0.22 的 `obdrv4.inf` 对 PID `060F` 只包含：

```text
USB\VID_2BC5&PID_060F&MI_00
```

一个带 `MI_00`，一个不带。二者不是相同的 Windows 设备匹配字符串，所以可能出现“官方安装程序显示成功，但深度设备仍没有使用 Orbbec 驱动”的情况。只反复安装 OpenNI2 或 Python 包不能解决这个问题，因为问题发生在 Windows 驱动匹配层。

可以用下面的命令确认自己的设备属于哪种情况：

```bat
pnputil /enum-devices /connected
```

如果看到 `USB\VID_2BC5&PID_060F`，但没有 `ORBBEC Depth Sensor` 或状态不是 `Started`，再使用下面的修复方法。

#### 本项目采用的解决方案

项目的 `installers/orbbec_pid060f_fix/` 中保留了当前机器验证过的 PID `060F` 修复驱动包。它基于 4.3.0.22 驱动，在 INF 的 32 位和 64 位设备列表中补充了：

```text
USB\VID_2BC5&PID_060F
```

由于修改 INF 会破坏官方目录文件的原始签名，修复包重新生成了目录文件，并使用本项目的测试证书签名。

> 此修复包不是 Orbbec 官方签名发行版。只有在官方 4.3.0.22 已安装、设备 ID 确认为不带 `MI_00` 的 `VID_2BC5&PID_060F`、且官方驱动无法匹配时才使用。普通用户和其他 PID 的设备优先使用官方安装程序。

在“以管理员身份运行”的 PowerShell 或 CMD 中进入项目目录，然后执行：

```bat
certutil -addstore Root installers\orbbec_pid060f_fix\Codex-Orbbec-PID060F-Test-Driver.cer
certutil -addstore TrustedPublisher installers\orbbec_pid060f_fix\Codex-Orbbec-PID060F-Test-Driver.cer
pnputil /add-driver installers\orbbec_pid060f_fix\obdrv4.inf /install
```

完成后重新插拔相机；如果设备没有刷新，重启 Windows。然后双击：

```text
check_depth_driver_windows.bat
```

本机修复后的实际结果为：

```text
Instance ID:        USB\VID_2BC5&PID_060F\...
Device Description: ORBBEC Depth Sensor
Class Name:         Orbbec
Status:             Started
Original Name:      obdrv4.inf
Driver Version:     4.3.0.22
Matching Device ID: USB\VID_2BC5&PID_060F
```

Windows 显示的驱动文件名可能是 `oem49.inf` 等动态编号，不需要与本机编号一致。关键是 `Original Name`、`Matching Device ID` 和 `Status`。

如果 Windows 拒绝加载测试签名驱动，不建议为了本项目关闭安全启动或全局禁用驱动签名检查；应恢复使用官方驱动，并向 Orbbec 获取原生包含该硬件 ID 的正式签名驱动。

#### “已识别”与“深度值有效”是两个检查阶段

设备显示为 `ORBBEC Depth Sensor / Started`，只说明 Windows 驱动已经绑定。还需要用 NiViewer 或本项目确认深度像素不是全部为 0：

```text
valid_ratio > 0
```

如果 OpenNI2 能启动但 `valid_ratio=0.000`：

1. 关闭 NiViewer、OrbbecViewer 和其他可能占用深度相机的程序。
2. 重新插拔相机，优先使用电脑直连 USB 接口。
3. 让相机对准其有效测距范围内、具有明显立体结构的物体，并等待数十帧预热。
4. 用 NiViewer 检查红外/深度画面，再运行 `check_camera_windows.bat`。
5. 若持续全零，说明驱动虽然已绑定，但深度传感器、红外发射、USB 连接或固件仍需进一步排查；不要仅凭设备管理器的 `Started` 判断数据正常。

### 0.5 安装 64 位 Python 依赖

在项目目录打开 PowerShell 或 CMD：

```bat
python --version
python -m pip install -r requirements.txt
```

依赖包括：

```text
opencv-python
numpy
PyYAML
openni
Pillow
```

`openni` 只是 Python 接口，不能代替 OpenNI2 Windows 运行库。

### 0.6 配置 OpenNI2 的 Win64 Release

双击：

```text
setup_openni_windows.bat
```

脚本会自动：

1. 从 `installers` 找到 OpenNI2 压缩包。
2. 仅解压 64 位 `Win64-Release`，跳过 Win32 和大型示例文件。
3. 找到 `Win64-Release/sdk/libs`。
4. 将运行库路径写入 `config.yaml` 的 `depth.openni2_redist`。

正确的运行库目录中必须存在：

```text
OpenNI2.dll
OpenNI2/Drivers/orbbec.dll
```

已经配置完成的项目通常不必重复运行此步骤。也可以在 GUI 中点击“从zip配置”或手动选择 `Win64-Release/sdk/libs`。

### 0.7 测试深度和 RGB

先双击：

```text
open_niviewer_windows.bat
```

NiViewer 能显示深度画面，说明 Windows 驱动和 OpenNI2 基本正常。关闭 NiViewer 后，再双击：

```text
check_camera_windows.bat
```

检查 RGB 与 Depth 是否都能被本项目打开。不要让 NiViewer 和采集程序同时占用深度相机。

---

## 1. 使用 GUI 拍摄数据集

双击：

```text
run_gui_windows.bat
```

推荐操作顺序：

1. 设置输出目录、起始编号、采集数量和自动拍摄间隔。
2. 确认 RGB 相机编号、分辨率和 OpenNI2 路径。
3. 点击“保存配置”。
4. 点击“打开相机/预览”。
5. 确认 RGB 和深度伪彩色画面正常。
6. 按 `S` 或点击“手动保存一组（S）”保存一组数据；也可以点击“开始自动采集”。

快捷键：

| 按键 | 功能 |
|---|---|
| `S` | 手动保存当前一组 RGB + Depth |

为了避免编辑文件名或参数时误拍，光标位于输入框中时 `S` 不会触发保存。先点击预览区域或空白处，再按 `S`。

### GUI 按钮

| 按钮 | 功能 |
|---|---|
| 保存配置 | 把界面参数写入 `config.yaml`，下次继续使用 |
| 应用参数 | 把曝光、增益等参数立即发送给已打开的 RGB 相机 |
| 打开相机/预览 | 打开 RGB 和深度相机并实时显示 |
| 关闭相机 | 停止预览并释放设备 |
| 开始自动采集 | 按设定间隔自动保存 |
| 停止自动采集 | 停止保存但保留预览 |
| 手动保存一组（S） | 立即保存当前一组数据 |

---

## 2. 修改相机参数

GUI 的“RGB 相机属性”支持曝光、亮度、对比度、饱和度、增益、伽马、锐度和白平衡等参数。

推荐调整流程：

1. 打开相机预览。
2. 点击参数右侧的“读取”查看当前值。
3. 每次只修改一个参数。
4. 点击“应用参数”。
5. 查看日志中的 `ok` 和 `actual` 值，并观察画面变化。
6. 确认效果后点击“保存配置”。

输入框留空表示不主动设置该属性。Windows 驱动不保证支持所有 OpenCV 属性；如果 `ok=False` 或 `actual` 不变，通常是驱动不接受该值。

手动曝光示例：

```yaml
color:
  cv2_properties:
    auto_exposure: 0.25
    exposure: -6
    gain: 16
    contrast: 32
```

手动曝光通常需要先关闭自动曝光。不同驱动的取值范围可能不同，应以“读取”得到的实际值和预览效果为准。

修改以下参数时，应先关闭相机，保存配置后重新打开：

- RGB 相机编号
- RGB 分辨率和 FPS
- 深度分辨率和 FPS
- OpenNI2 运行库路径

---

## 3. 输出文件

默认输出到 `dataset/`。每次保存一组：

```text
6_Color.jpg
6_Depth.png
6_DepthVis.jpg
6_Info.json
```

| 文件 | 用途 |
|---|---|
| `*_Color.jpg` | RGB 彩色图，可用于 YOLO 标注和训练 |
| `*_Depth.png` | 16-bit 原始深度图，通常以毫米为单位 |
| `*_DepthVis.jpg` | 供人眼检查的深度伪彩色图 |
| `*_Info.json` | 时间戳、相机参数、深度有效率等信息 |

读取原始深度图时必须保留 16 位数据：

```python
import cv2

depth = cv2.imread("6_Depth.png", cv2.IMREAD_UNCHANGED)
print(depth.dtype)       # uint16
print(depth[240, 320])   # 该像素的深度值
```

普通图片查看器打开 `Depth.png` 时可能显示得很黑，这不代表文件损坏；人工查看请使用 `DepthVis.jpg`。

如果已有同名文件且 `overwrite: false`，程序不会覆盖它。继续拍摄前应把“起始编号”改成尚未使用的编号。

---

## 4. 命令行模式

检查相机：

```bat
python capture_dataset.py --mode check --config config.yaml
```

只预览、不保存：

```bat
python capture_dataset.py --mode preview --config config.yaml
```

按照配置自动采集：

```bat
python capture_dataset.py --config config.yaml
```

临时覆盖编号、数量和间隔：

```bat
python capture_dataset.py --config config.yaml --start-index 30 --count 100 --interval 10
```

含义：从编号 30 开始，共拍摄 100 组，每 10 秒保存一组。

---

## 5. 整理后的项目结构

```text
astra_dataset_capture/
  installers/                     # 首次安装所需文件
    SensorDriver_V4.3.0.22.exe
    OpenNI_2.3.0.86_..._windows.zip
    orbbec_pid060f_fix/            # 本机 PID_060F 不带 MI_00 时的测试签名修复驱动
  third_party/OpenNI2/             # 解压后的 Win64 OpenNI2 运行库和 NiViewer
  tools/                            # RGB 设备编号检查工具
  dataset/                          # 用户采集数据，不会在清理时删除
  capture_gui.py                    # 推荐使用的 GUI
  capture_dataset.py                # 采集核心和命令行入口
  config.yaml                       # 当前配置
  requirements.txt                  # Python 依赖
  setup_openni_windows.py/.bat      # 配置 OpenNI2
  check_depth_driver_windows.bat    # 检查 Windows 深度驱动
  check_camera_windows.bat          # 检查 RGB + Depth
  list_rgb_devices_windows.bat      # 查找 RGB 相机编号
  open_niviewer_windows.bat         # 单独测试深度画面
  preview_windows.bat               # 只预览
  run_gui_windows.bat               # 启动 GUI
  run_capture_windows.bat           # 自动采集
```

项目不使用 OrbbecSDK v1.10、OrbbecViewer 或旧版 4.3.0.17/4.3.0.20 驱动，因此这些重复内容不需要放入项目。

---

## 6. 常见问题

### 能看到 RGB，但没有 Depth

依次检查：

1. `check_depth_driver_windows.bat` 是否显示 `ORBBEC Depth Sensor` 和 `Status: Started`。
2. 设备管理器中深度设备是否有黄色感叹号。
3. `config.yaml` 的 `depth.openni2_redist` 是否指向 `Win64-Release/sdk/libs`。
4. 该目录是否包含 `OpenNI2.dll` 和 `OpenNI2/Drivers/orbbec.dll`。
5. NiViewer 是否能显示深度图。

### RGB 显示成笔记本摄像头

双击：

```text
list_rgb_devices_windows.bat
```

逐个测试能打开的编号，把 Astra RGB 对应编号填入 GUI 的“RGB 编号”，然后保存配置并重新打开相机。

### NiViewer 能用，但程序打不开 Depth

先彻底关闭 NiViewer。深度设备通常不能被两个程序同时占用。然后检查 Python 是否为 64 位，以及 OpenNI2 路径是否选择了 `Win64-Release/sdk/libs`。

### GUI 显示不完整

把 Windows 显示分辨率调整到接近或高于 1920×1440，并适当降低“缩放”比例；重新启动 GUI 后生效。

### RGB 画面严重过曝，修改曝光值却没有变化

本机实测发现 DirectShow (`dshow`) 虽然会返回曝光参数设置成功，并且可以读回 `-6` 到 `-12`，但实际图像亮度不发生变化。此时继续降低曝光值没有意义。

将 GUI 的“后端”改为 `msmf`，关闭并重新打开相机。本项目当前推荐配置为：

```yaml
color:
  backend: msmf
  cv2_properties:
    auto_exposure: 0.25
    exposure: -6
    brightness: 0
    gain: 0
    gamma: 100
```

在同一场景测试中，切换到 MSMF 后，接近纯白的高光像素比例从约 55% 降到约 2%，说明曝光控制实际生效。MSMF 下当前相机把手动曝光限制在 `-6`，设置更低的值仍会读回 `-6`，应以日志中的 `actual` 为准。
