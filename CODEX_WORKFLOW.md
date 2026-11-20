# Codex / DeepSeek Harness 联动入口

安装时使用 `--agent codex`、`--agent deepseek` 或 `--agent both`。安装后，在对应助手的新对话中使用：

> 使用 $soundnotes-class-notes，把这个课堂视频整理成笔记并存入飞书。

完整规则保存在 [skills/soundnotes-class-notes/SKILL.md](skills/soundnotes-class-notes/SKILL.md)，以此为准。

安装器将 skill 复制到 `$CODEX_HOME/skills`（未设置则 `~/.codex/skills`），并在安装副本旁写入 runtime.json，让当前助手找到解释器与数据目录。仓库中的 skill 不携带开发者机器路径。

链路为：当前助手 → SoundNotes CLI → 本地/API 转写 → 当前助手读取原文并总结 → 飞书 CLI 创建文档并回查。

首次使用必须准备 FFmpeg、本地 ASR 环境或自己的 API Key，以及自己的飞书登录。安装不会下载 ASR 模型、发起收费 API 或创建飞书应用。CLI 路径/模型检查失败时先解决配置，不把失败任务当成完整课程。

skill 不会让独立 GUI 自动总结；总结和飞书写入由运行该 skill 的助手完成，使用其模型的 token。默认不覆盖已有文档，上传失败保留本地笔记；写入结果不明确时先查证，避免重复创建。

DeepSeek Harness 的副本安装到 `$DSH_HOME/skills`（默认 `~/.dsh/skills`），调用时可直接说“使用 soundnotes-class-notes”，无须 `$` 语法。宿主必须提供文件与命令工具，并允许访问程序和媒体；远程/沙箱环境不能假定能读取宿主机任意路径。
