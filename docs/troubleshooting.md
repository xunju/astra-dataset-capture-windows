# 故障排查与历史实验

整理时间：2026-10-25。硬件实验来自[原始会话总结](history/README.md)，本次不重新操作设备。版本号、OEM 编号、时间戳与结果应视为历史样本。

## 已知状态

| 层次 | 最后记录 | 结论边界 |
|---|---|---|
| RGB | UVC / usbvideo.inf，可获取 1920×1080 | 仍要核对实际相机编号，避免内置摄像头 |
| 官方深度驱动 | 包在仓库但无法匹配本机裸 PID060F | 安装器成功不等于绑定 |
| 修改后的测试驱动 | Orbbec 类、Started、ProblemCode 0 | 只验证过当次 Windows 会话，重启后未验证 |
| OpenNI2 | 能开深度流，640×480 uint16 | 连续 60 帧全零，未恢复有效测距 |
| RGB 曝光 | MSMF 比 DirectShow 显著改善过曝 | 自动曝光编码与低于 -6 的行为未确认 |

## 驱动匹配与 PID060F

历史本机深度 ID：

```text
USB\VID_2BC5&PID_060F&REV_0001
USB\VID_2BC5&PID_060F
```

官方 `obdrv4.inf` 4.3.0.22 对该 PID 的匹配项为：

```text
USB\VID_2BC5&PID_060F&MI_00
```

早期 Windows 报 Code 28 / `0xC0000490`，深度归为 Unknown；RGB 则独立通过 usbvideo.inf 工作。查过的 4.3.0.4、.17、.20、.22 均未发现对应裸 PID 匹配项。后续通过补充匹配、重签 CAT 才绑定。这里验证的是**本机遇到的匹配差异**，没有确定设备为何以该形式枚举。

Windows 复合设备的父节点本来可以没有 MI 后缀，接口子节点的 MI 来自接口编号；单看父节点 ID 不能判断固件损坏。需查完整设备树、硬件/兼容 ID、子节点、服务与描述符，参见 [Microsoft USB 标识说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/standard-usb-identifiers)。不要把父节点直接绑定实验驱动当成所有相机的通用修复。

### 先取证

运行项目的 `check_depth_driver_windows.bat`。也可在 PowerShell 按实际实例 ID 查询：

```powershell
Get-PnpDevice -PresentOnly |
    Where-Object { $_.InstanceId -match 'VID_2BC5' -or $_.FriendlyName -match 'Orbbec|Astra' } |
    Format-List Status,Class,FriendlyName,InstanceId

# 用上一条输出替换示例值，不要照抄旧实例路径。
$astraId = 'USB\VID_2BC5&PID_060F\替换为实际实例后缀'
Get-PnpDeviceProperty -InstanceId $astraId |
    Where-Object { $_.KeyName -match 'HardwareIds|CompatibleIds|Parent|Children|Service|Driver|Problem' } |
    Format-List KeyName,Data

pnputil /enum-devices /problem
pnputil /enum-drivers
Select-String -Path "$env:windir\INF\setupapi.dev.log" -Pattern 'VID_2BC5&PID_060F' -Context 5,20
```

某些 pnputil 选项因 Windows 版本而异，以 `pnputil /?` 为准。对比日志中对应实例与时间段，不要把所有历史错误混在一起。安装列表、DriverStore 列表和设备当前绑定是不同证据。

### 测试驱动包的历史处理

`installers/orbbec_pid060f_fix/` 保留导出的修复包，未在本次改动其任何字节：

- 在 INF 的 NTx86/NTamd64 段加入裸 PID060F，原 MI_00 项保留；现有包只具备核验过的 amd64 SYS，不能据 INF 有 NTx86 段就称支持 32 位安装。
- `obdrv4.sys` 为 61,568 字节，历史记录表示未修改其二进制。
- INF 指向 `obdrv4-test.cat`，包中有根目录 SYS 与 `amd64/obdrv4.sys`；不要删除 amd64 副本，INF 的 SourceDisks 路径使用它。
- 公钥证书为 `Codex-Orbbec-PID060F-Test-Driver.cer`，指纹 `10FA59C07658357FF93A4214AE007AF00792862A`，历史有效期 2026-07-13 至 2028-07-13。
- 本次文件检查中安装器和 CAT 的 Authenticode 状态均为 Valid；CAT 的信任结果依赖本机已有证书环境，不证明在别的电脑、重启后或全部内核策略下可加载。

历史最初直接修改 INF 后，日志报 `0xE000024B`：CAT 不包含新 INF 的哈希。后来使用 Windows SDK 10.0.26100.0 的 makecat.exe（当时未找到 Inf2Cat）生成包含 INF 和 amd64 SYS 哈希的新目录，再以 signtool `/fd SHA256` 签名。证书公钥导入 LocalMachine 的 Root 与 TrustedPublisher。

当时直接执行 pnputil 曾拒绝访问；经真正管理员 UAC 提升才安装成功。历史发布编号是 oem49.inf，服务 obdrv4，匹配裸 PID060F，ProblemCode 0、无需重启。`signtool verify /pa` 验证 CAT 成功；对 SYS 的 `/kp` 检查没有链到 Microsoft 根，不能把前者当成后者的保证。

当时曾设过 testsigning on，但未重启；最后已设回 off，退出码为 0。私钥所在 CurrentUser\My 证书条目已删除，仅保留系统受信任公钥。**重启后持续加载从未验证**。本仓库不包含私钥，不能重新签名，也不提供关闭 Secure Boot、禁用全局签名检查或刷写固件的操作流程。

历史安装命令（会变更系统信任和驱动，只适用于已确认的实验场景，管理员执行）：

```powershell
certutil -addstore Root installers\orbbec_pid060f_fix\Codex-Orbbec-PID060F-Test-Driver.cer
certutil -addstore TrustedPublisher installers\orbbec_pid060f_fix\Codex-Orbbec-PID060F-Test-Driver.cer
pnputil /add-driver installers\orbbec_pid060f_fix\obdrv4.inf /install
```

优先官方驱动。如果系统策略不接受此包，应向 Orbbec 获取与实际 ID 匹配的正式驱动。卸载实验包或证书属于单独的系统维护任务，需要先确认实际 OEM 编号和依赖；删除本项目不会自动卸载它们。

## 全零深度帧

历史联合检查：

```text
[check] RGB OK: shape=(1080, 1920, 3)
[depth] OpenNI2 depth stream started
[check] Depth OK: shape=(480, 640), dtype=uint16, valid_ratio=0.000
```

这里的日志用词 `Depth OK` 只说明读取成功，不是像素有效。一次联合工具调用退出码 1 的具体原因没有足够证据；随后只读深度的独立连续 60 帧测试全零，正常退出码 0。

可将下列代码保存到项目根目录的临时脚本，再在正确 Python 环境执行：

```python
import numpy as np
from capture_dataset import load_config, DepthCamera

cam = DepthCamera(load_config('config.yaml'))
try:
    cam.open()
    for i in range(60):
        depth, _ = cam.read()
        if depth is None:
            print(f'frame={i+1} missing frame', flush=True)
            continue
        valid = depth[depth > 0]
        print(f'frame={i+1} shape={depth.shape} dtype={depth.dtype} '
              f'valid_ratio={valid.size/depth.size:.6f} '
              f'min={int(valid.min()) if valid.size else None} '
              f'max={int(valid.max()) if valid.size else None}', flush=True)
finally:
    cam.release()
```

建议顺序：关闭占用程序 → 重新插拔且 USB 直连 → 排除遮挡并对准合适距离的立体目标 → 等待预热 → NiViewer 对照 IR/深度 → 读取准确型号、固件、支持模式和 OpenNI 日志。协议、供电、红外发射器、深度模组和场景都是待查方向；没有足够证据认定硬件坏了或固件错了。

原数据集中早期 0–6 深度文件很小，7、8 曾有非零迹象，这是历史总结描述；本次归档时 dataset 目录为空，不能重新检查，也不能以这些描述覆盖最后的连续全零结果。

## RGB 过曝与属性不生效

| 历史实验 | 观察 |
|---|---|
| 用户最初图片 | 平均灰度约 251，>=250 像素约 78.5% |
| DirectShow | 曝光 -6 至 -12 可读回，画面不变；平均约 204，高光约 55% |
| MSMF 最终配置 | 1920×1080、曝光请求 -6、增益 0；平均约 87，高光约 2.5% |

这些是不同阶段、当时场景的统计，不是通用验收阈值。MSMF 下低于 -6 的请求仍读回 -6；是范围限制还是被忽略没有定论。自动曝光请求 1/0 都读回 0，模式语义没有可靠确认。

实用处理：先核对相机编号，再切换 msmf 并重新打开；每次只改一项，同时检查 set 返回、actual 读回与画面。null 只表示不设置。对焦曾 `focus=-1` 且 set=False，没有确认设备支持。

## 其他已尝试方案与对照

- 官方 4.3.0.22 安装器与朋友包内驱动哈希相同，换 Viewer 版本不等于换底层驱动。
- OrbbecSDK v1.10.27 的 HelloOrbbec 曾报告设备数 0；后来还部署过 v1.10.22。二者都不能证明当前应用数据已正常。
- 朋友 Windows 11 的 Viewer 包留有 Color.png、Depth.png、Depth.raw、元数据 CSV 成功日志，仅代表朋友机器。
- UVC 元数据注册脚本用于帧元数据，与当前 OpenNI 专用驱动 Code 28 不是同一层；历史未执行该脚本。参见[官方环境配置](https://orbbec.github.io/OrbbecSDK/doc/tutorial/English/Environment_Configuration.html)。
- 最有价值的对照是同一相机、同一线缆在朋友机器采集时的完整硬件/兼容 ID、父子节点、绑定 INF、版本、服务与签名。

在朋友电脑确认实际绑定的 oemXX.inf 后，可由朋友在管理员终端导出（以下 X 必须替换）：

```powershell
New-Item -ItemType Directory -Force D:\OrbbecDriverBackup
pnputil /export-driver oemXX.inf D:\OrbbecDriverBackup
```

旧官方来源：[OrbbecSDK Releases](https://github.com/orbbec/OrbbecSDK/releases)、[v1.10.22](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.22)、[4.3.0.22 驱动下载](https://dl.orbbec3d.com/dist/drivers/win32/astra-win32-driver-4.3.0.22.zip)。保存校验值见 [installers/README.md](../installers/README.md)。
