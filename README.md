# Astra Pro Plus RGB-D 数据集采集工具

> **2026-10-25 归档说明**：已保存 Windows 安装、驱动排查、采集 GUI、曝光调整与历史会话。最后一次历史实测中，深度驱动已绑定且 OpenNI2 可接收帧，但连续 60 帧深度值全为 0；有效测距仍未解决。本次整理只验证文件与程序，不重新安装驱动、不操作相机或修改系统安全设置。不能把这个归档视为全功能已验证的发行版。

完整材料下载：[归档 Release](https://github.com/xunju/astra-dataset-capture-windows/releases/tag/archive-2026-10-25)。Git 中保存源码、说明和测试驱动；Release 的完整 ZIP 另含官方安装包与解压后的 OpenNI2。仓库为私有，需要账号访问权限。

| 文档 | 内容 |
|---|---|
| [Windows 全流程](docs/windows-workflow.md) | 环境、驱动、OpenNI2、检查、GUI、采集和参数调整 |
| [故障排查与实验记录](docs/troubleshooting.md) | Code 28、PID060F、测试签名、全零深度、RGB 过曝 |
| [归档与恢复](docs/archive-and-restore.md) | 源码/完整包区别、哈希校验、恢复步骤、文件清单 |
| [原始会话总结](docs/history/README.md) | 三份逐字保存的历史材料和原始 README、配置 |

```mermaid
flowchart TD
    A[下载完整归档并解压] --> B[安装官方深度驱动]
    B --> C[检查实际设备 ID 和绑定状态]
    C --> D{深度驱动 Started?}
    D -->|否| E[按设备树、INF、SetupAPI 日志排查]
    E --> C
    D -->|是| F[准备 64 位 Python 并安装依赖]
    F --> G[配置 OpenNI2 Win64]
    G --> H[NiViewer 与联合检查]
    H --> I{深度有效像素大于 0?}
    I -->|否| J[检查 IR、场景、USB、协议；记录未解决状态]
    I -->|是| K[启动 GUI，确认 RGB 编号与画面]
    K --> L[保存配置，按 S 手动采集或定时采集]
    L --> M[检查 uint16 深度、Info 和输出编号]
```

本项目用于在 Windows 上采集 **Orbbec Astra Pro Plus** 的 RGB 彩色图和深度图：

- RGB：通过 Windows UVC/OpenCV 读取
- Depth：通过 Orbbec OpenNI2 读取
- 支持 GUI 实时预览、按 `S` 手动拍摄和定时自动拍摄
- 保存 RGB、16-bit 深度图、深度伪彩图和采集信息

> 推荐环境：Windows 10/11 64 位、64 位 Python、显示器分辨率以 1920×1440 为基准。分辨率较低时，GUI 操作区可能显示不完整。

---

## 0. 第一次使用：安装 Release、驱动并识别深度相机

### 0.1 解压项目 Release

从上面的归档 Release 下载 `astra-windows-complete-2026-10-25.zip`，先完整解压，再运行其中的脚本。不要直接在压缩包预览窗口中启动程序。GitHub 自动生成的 Source code ZIP 不含完整安装材料。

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
| USB 组合设备（若枚举存在） | `USB Composite Device` | Windows 通用父驱动 `usbccgp` |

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

如果只有 `USB Camera` 而没有正常工作的深度节点，只能确认 RGB 已识别。先查询所有 `VID_2BC5` 节点与问题代码；设备可能尚未枚举，也可能位于 Unknown 类。不要只按 Orbbec 类筛选后就断言设备不存在，也不要直接重复安装。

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

如果设备完整硬件 ID 中存在不带 `MI_00` 的 `USB\VID_2BC5&PID_060F`，且官方驱动未绑定、日志确认没有匹配项，再评估下述历史实验方案。单看父节点不带 `MI_00` 不能诊断故障或固件损坏，需同时查看子节点、兼容 ID 和驱动。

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

历史记录只验证过当次 Windows 会话能绑定并加载，重启后持续加载未验证。若系统拒绝签名，停止该方案并寻求厂商正式驱动；不要通过关闭安全启动来绕过策略。安装后重新查询设备状态，再双击：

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
    gain: 0
    contrast: null
```

手动曝光通常需要先关闭自动曝光，但 `0.25`/`0.75` 不是所有后端通用的模式编码。本机 MSMF 自动模式行为未可靠确认；示例只保存历史请求值，应同时检查读回值和实际画面。

修改以下参数时，应先关闭相机，保存配置后重新打开：

- RGB 相机编号
- RGB 后端（如 msmf / dshow）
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
  dataset/                          # 采集输出；归档时目录存在但没有文件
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

采集程序依赖 OpenNI2，不依赖 OrbbecSDK C/C++ 或 OrbbecViewer。历史排查使用过这些工具，记录见 docs/troubleshooting.md；旧 SDK、Viewer 和旧版驱动二进制已在此前清理中删除，本次不能恢复不存在的文件。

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

历史同一场景测试中，切换到 MSMF 后，高光像素比例从约 55% 降到约 2.5%，最终平均亮度约 87；这些数字不是本次复测。请求更低曝光时仍读回 `-6`，尚未区分范围限制与驱动忽略。参数返回成功、读回值变化都不能替代实际画面验证；上述值只适用于当时场景，不是通用最佳设置。
