# 归档与恢复

归档仓库：[xunju/astra-dataset-capture-windows](https://github.com/xunju/astra-dataset-capture-windows)（私有）。归档标签：`archive-2026-10-25`。这是历史项目的保存点，不代表深度测距故障已修复。

## 保存范围

| 位置 | 内容 |
|---|---|
| Git main / 标签 | Python 源码、BAT 工具、相对路径配置、文档、原始会话总结、原 README/配置、测试驱动含公钥 |
| Release 完整 ZIP | 上述全部工作文件，加官方驱动 EXE、OpenNI 原 ZIP、已有 Win64 解压目录、原有缓存与空目录 |
| Release MANIFEST.json | 完整 ZIP 每个文件的相对路径、字节数与 SHA256 |
| Release SHA256SUMS.txt | 完整 ZIP 和 MANIFEST.json 的 SHA256 |
| docs/file-manifest.json | 仓库内的安装器、OpenNI ZIP、运行库与修复驱动清单，便于独立核对 |

GitHub 的普通 Git 文件大小上限为 100 MiB，因此 119,718,464 字节的 OpenNI ZIP 通过 Release 保存，参见 [GitHub 大文件说明](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)。不依赖 Git LFS；下载完整 ZIP 即可获得安装材料。

本次整理前实际项目为内层 `astra_dataset_capture/`，外层 `.git` 为空并非有效仓库，未发现可迁移的提交历史。本次在内层初始化仓库并提交，GitHub 根目录直接是采集程序，不多套一层路径。

归档时 dataset 为空，没有采集照片可以上传。总结中提到的旧照片、已删除 SDK/Viewer 和旧流程图不在本地项目中；没有假装将它们归档。不会打包 Python/Conda 环境、Windows DriverStore、证书私钥或当前机器系统状态。

## 完整恢复

1. 登录有访问权限的 GitHub 账号，打开[归档 Release](https://github.com/xunju/astra-dataset-capture-windows/releases/tag/archive-2026-10-25)。
2. 下载 `astra-windows-complete-2026-10-25.zip`、`MANIFEST.json`、`SHA256SUMS.txt`。
3. 在 PowerShell 运行 `Get-FileHash .\astra-windows-complete-2026-10-25.zip -Algorithm SHA256`，与 SHA256SUMS 对照；同时校验 MANIFEST.json。
4. 完整解压至 D/E 盘。不要在压缩包预览中启动程序。ZIP 中包含一个 `astra_dataset_capture/` 顶层目录。
5. 可用下面代码逐一检查解压结果（在该顶层目录运行，MANIFEST.json 路径按下载位置调整）：

```python
import hashlib
import json
from pathlib import Path

root = Path.cwd()
manifest = json.loads(Path('../MANIFEST.json').read_text(encoding='utf-8'))
for item in manifest['files']:
    path = root / item['path']
    assert path.stat().st_size == item['bytes'], str(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256'], str(path)
print(f"OK: {len(manifest['files'])} files")
```

6. 按 [Windows 全流程](windows-workflow.md)准备 64 位 Python、检查设备、配置 OpenNI、验证有效帧再采集。测试驱动不会因解压而自动安装，系统证书也不会自动导入。

ZIP 没有 `.git` 元数据。如需继续开发，可先克隆源码，再将完整 ZIP 中的 installers 和 third_party 合并进去：

```powershell
git clone https://github.com/xunju/astra-dataset-capture-windows.git
cd astra-dataset-capture-windows
git checkout main
```

`third_party/` 和大安装包被 .gitignore 排除。源码克隆仍需从完整 Release 取得它们；GitHub 自动生成的 Source code ZIP 不含这些文件。

## 环境记录与验证范围

本次实际使用的解释器是 `D:\Python\python.exe`，Python 3.12.7 x64；可导入的版本如下（仅记录，不作为通用兼容性保证）：

```text
opencv-python==4.11.0.86
numpy==2.0.2
PyYAML==6.0.1
openni==2.3.0
Pillow==11.2.1
```

历史还使用过 `D:\Python\envs\astra_capture` 的 Python 3.10.20 和其他依赖版本，见原始总结。requirements.txt 仍保留原依赖清单，未伪造单一锁定环境。

归档检查包含 Python 语法与 CLI 帮助、相对运行库查找、合成 RGB-D 文件保存及防覆盖、安装包哈希、原始总结字节一致、完整 ZIP 清单，以及远端提交和 Release 下载哈希。合成图像检查不能证明真实相机已正常；本次没有重新运行相机、安装驱动、刷固件、重启或更改安全设置。

本地删除只针对 `E:\临时文件夹\astra_dataset_capture`。系统驱动、系统受信任公钥、Conda 环境、项目外的附件和其他目录不属于本次删除范围。只有远端提交与完整归档核对成功，才执行删除。
