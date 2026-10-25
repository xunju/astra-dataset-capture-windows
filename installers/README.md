# 安装材料与来源

源码仓库跟踪 `orbbec_pid060f_fix/` 测试驱动包；体积较大的官方安装器、OpenNI ZIP 与解压运行库保存在[完整归档 Release](https://github.com/xunju/astra-dataset-capture-windows/releases/tag/archive-2026-10-25)中。

| 文件 | 字节数 | 本次核对 SHA256 |
|---|---:|---|
| SensorDriver_V4.3.0.22.exe | 4,438,960 | `45EAC15BCA9428A944258B784443D96A23368ED56BFBA346EFF3536E8C94E146` |
| OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows.zip | 119,718,464 | `3D80C36EFCFF55CEB85B9D3B1976F7C1D230A9132BA99BB421FD697F33D8849F` |

官方驱动历史下载地址：[astra-win32-driver-4.3.0.22.zip](https://dl.orbbec3d.com/dist/drivers/win32/astra-win32-driver-4.3.0.22.zip)。此链接对应外层压缩包，表中哈希对应内部 EXE，不能混用。OpenNI ZIP 是原项目已有文件，原始精确下载 URL 未记录，不能编造。

安装器本次 Authenticode 为 Valid，签署者 Orbbec Inc.。测试 CAT 本次也为 Valid，签署者是本地实验用 `Codex Orbbec PID060F Test Driver`，不是厂商正式发行签名。详见[实验边界](../docs/troubleshooting.md)。归档保留第三方材料原样及原包内已有的许可材料，不声明其属于本项目原创，也不扩大其许可。

已删除的 SDK v1.10.27 仅有历史哈希记录：`E50E83AE8854A2F6A5B90F751B4BFB2ACE2FF57ED5207E8107DE7D475D6B292D`；该 ZIP 不在本次完整归档内。旧 4.3.0.17/.20、SDK、Viewer 也已在此前清理中删除。

不要更改修复包 INF 或删除 `amd64/obdrv4.sys` 后继续使用现有 CAT；任何修改都需要重新验证包完整性。公钥 CER 不含签名私钥，本项目不保存私钥。
