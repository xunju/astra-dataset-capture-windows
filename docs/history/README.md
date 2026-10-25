# 历史材料与证据边界

本目录保存用户在 2026-10-25 提供的三个会话总结，原文件逐字复制，保留原始换行。它们是历史会话的总结，未附完整终端日志；其中的硬件状态、截图统计和安装结果不是本次重新测得。

| 文件 | 主要内容 |
|---|---|
| [01](session-summaries/01-initial-enumeration-and-driver-investigation.txt) | 最初 Code 28、裸 PID060F、多个官方包、朋友电脑对照建议 |
| [02](session-summaries/02-capture-gui-cleanup-and-exposure.txt) | 后续有效驱动导出、GUI 的 S 快捷键、清理、MSMF、最终配置 |
| [03](session-summaries/03-driver-binding-and-zero-depth.txt) | 含两段不同阶段交接：重装官方驱动；后来测试签名绑定与连续 60 帧全零 |

以上编号用于索引，不代表每一段文本严格按时间排序。发生冲突时，采用更后阶段的实测描述，并保留未证实内容的边界：

- “修改 INF 实验未安装”是早期状态；后续记录明确安装了重新签名的修复包，并加载成功。
- Code 28 是早期状态；后续记录显示 Started / ProblemCode 0。
- 驱动加载成功后，深度仍全零；有效测距没有恢复。
- `oem10.inf`、`oem49.inf` 是当时机器分配值，不能写死到其他机器的命令。
- 朋友 Viewer 包内成功日志不能当成本机取得深度的证据。
- 历史 Python/依赖版本来自不同解释器，不能合并成一份通用版本锁定。

`original-files/` 保存整理前的 README、config.yaml 和驱动检查入口。原 README 中的固有假设（如曝光 -6 是确定硬件限制）已在主文档更正；原文仍供追溯。原配置的绝对 E 盘路径已在正式配置改为项目相对路径，其他采集参数保持原值。

本次没有附带完整旧聊天、之前已经删除的 SDK/Viewer、缺失的历史照片或签名私钥。总结提到的旧流程图未放在项目目录中，本次使用 README 的 Mermaid 流程图表达准确顺序。
