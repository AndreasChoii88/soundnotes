<div align="center">

<img src="soundnotes/ui/logo.png" alt="SoundNotes 标志" width="96">

# SoundNotes

**把课堂录音和视频转成可搜索的原文，再按需要整理成笔记。**

![Desktop macOS + Windows](https://img.shields.io/badge/Desktop-macOS%20%2B%20Windows-275DB4)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3977AC)
![Audio FFmpeg](https://img.shields.io/badge/Audio-FFmpeg-16744A)
![ASR Qwen](https://img.shields.io/badge/ASR-Qwen-6247BB)
![License MIT](https://img.shields.io/badge/License-MIT-21834D)

**[安装与转写](#start)**　·　[下载源码 ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip)　·　[恢复转写](docs/ASR-RECOVERY.md)

</div>

---

两段录音来自同一节课，可以按顺序合成一份稿。几场访谈需要单独归档，就让每个文件各自成稿。转写完成后，随时从资料库找回原文、搜索关键词，或导出 TXT 和 Markdown。

> **开始前**　准备 Python 3.11+、FFmpeg 和自己的千问百炼 API Key。SoundNotes 在本机提取音轨，**音频分段会发送给千问 API 并按服务商规则计费**。当前版本按中文识别，界面可在简体中文和 English 之间切换。

## 🎬 操作演示

![从 SoundNotes 资料库查找摄影课，在原文中搜索光线并打开导出菜单](docs/media/demo.gif)

示例使用虚构的摄影课记录，演示如何从文件名找到一节课，再从原文定位「光线」出现的段落。时长和转写内容仅用于展示界面。

## 🧭 工作流程

```mermaid
flowchart LR
    A["音视频"] --> B["本机分段"]
    B --> C["千问识别"]
    C --> D["本机原文"]
    D --> E["检索与导出"]
    D -->|可选| F["AI 整理"]
    F --> G["笔记或飞书"]
```

## ✨ 核心功能

| 你想做什么 | SoundNotes 如何处理 |
| --- | --- |
| 整理一批录音 | 拖放或多选 MP3、WAV、M4A、FLAC、MP4、MOV、MKV、WebM 等文件。选择「合并」时，全部完成后按队列顺序生成合并稿 |
| 接着转写长录音 | 分段并发识别，保存每段结果。遇到临时故障会重试未完成部分，限流时降低并发 |
| 找一句原话 | 在资料库按文件名或状态筛选，打开原文后搜索正文、复制文字或导出 |
| 对照原文和笔记 | 保留转写原文，另存 AI 整理结果。需要发布时可以接入飞书 |

<a name="start"></a>

## 🚀 安装与第一次转写

[下载源码 ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip) 并解压，在含有 `pyproject.toml` 的目录打开终端。先确认 `ffmpeg -version` 可以运行，或在应用设置里指定 FFmpeg 可执行文件。

### macOS

桌面窗口使用系统 WebKit。用 Python 3.11 或更新版本创建独立环境。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
.venv/bin/python -m soundnotes.gui
```

### Windows · PowerShell

需要 Microsoft Edge WebView2 Runtime。下面用虚拟环境内的解释器直接启动。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[gui]"
.\.venv\Scripts\python.exe -m soundnotes.gui
```

再次打开时只需运行对应的最后一行命令。

### 先转写一小段

1. 在「设置」中核对千问 API 地址并填写 Key。默认使用 `qwen3-asr-flash`，配置示例见 [config.example.toml](config.example.toml)。
2. 拖入一段短录音，点击「开始转写」。批量导入时，先核对队列顺序，再选「分开」或「合并」。
3. 完成后打开原文，搜索一句听到的话，核对人名和专业术语。点击「导出」选择 TXT 或 Markdown。

> **转写中断时**　保留原文件和任务目录，沿用同一份文件与识别配置继续转写。强制重转会重新提交所有分段，可能再次计费。详见 [异常恢复规则](docs/ASR-RECOVERY.md)。

## 📝 从原文整理出笔记

只需要原文时，导出即可。需要整理时，在「设置」中选择 AI 助手并检查「AI 提示词」，然后从原文页发起交接。

**默认提示词包含导入飞书的要求。** 如果只想在本地保留 Markdown，可以将提示词改成下面这段。

> 按课程主题整理 Markdown 笔记。每个主题保留一个原文例子，最后列出老师布置的练习。听不清的地方标为「待核对」。仅输出 Markdown。

| 方式 | 前提与结果 |
| --- | --- |
| Alma、Codex、DeepSeek Harness | 需要在本机安装并配置对应命令行工具。助手接收原文与提示词，结果保存为 `ai-notes.md` |
| 飞书文档 | 需安装并授权 `lark-cli`。提示词要求发布且助手返回发布指令时，SoundNotes 会新建文档 |
| Grok Bot | 在设置中填写例行任务的 Webhook 地址与密钥。应用显示提交状态，处理进度和结果在 Grok Bot 中查看 |

## ⌨️ 命令行与配置

在已激活的 Python 虚拟环境中，将千问 Key 设为环境变量 `DASHSCOPE_API_KEY`。已安装桌面版可跳过第一行，已有 `config.toml` 可跳过第二行。把示例文件名换成实际路径后，最后一条命令会调用付费接口。

```sh
python -m pip install .
soundnotes init
soundnotes doctor
soundnotes transcribe "recording.mp4"
```

`doctor` 只在本地检查 FFmpeg 和配置，不能判断 Key 的余额或有效性。`transcribe` 成功后返回 `transcript.txt` 与 `transcript.md` 的路径。

<details>
<summary>调整长录音的上传体积和并发数</summary>

默认每段 60 秒，使用 WAV 和 3 路并发。网络上行较慢时，可尝试以下设置。将它们放在 `config.toml` 的首个小节（如 `[api]`）之前，已有字段直接修改。

```toml
chunk_seconds = 60
audio_codec = "opus"
opus_bitrate = 32
api_workers = 6
```

Opus 需要 FFmpeg 支持 `libopus`。可用分段长度为 10–60 秒，并发数为 1–12。请先用短录音比较识别质量与耗时。修改编码或分段参数可能产生新的任务记录。

</details>

## 🔒 数据与隐私

- **本机**　原文件保留在原位置。配置、分段记录和转写稿默认保存到用户目录下的 `.soundnotes/`，可用 `SOUNDNOTES_HOME` 更改位置。
- **语音识别**　视频先在本机提取音轨，识别请求携带音频分段。桌面版在 macOS 上可将 Key 存入系统钥匙串，Windows 窗口中输入的 Key 仅用于当前会话。
- **可选服务**　交给助手或 Webhook 会传递转写原文和提示词。导入飞书会将整理结果写入云端。处理课堂、会议或访谈前，请确认内容适合发送给所选服务。

## 🧱 技术栈与开发

| 路径 | 职责 |
| --- | --- |
| [soundnotes/core.py](soundnotes/core.py) | Python、FFmpeg、千问请求、分段缓存与恢复 |
| [soundnotes/gui.py](soundnotes/gui.py) · [ui/](soundnotes/ui/) | pywebview 桌面窗口、批量队列、资料库和原文阅读 |
| [soundnotes/cli.py](soundnotes/cli.py) | 命令行入口与本地环境检查 |
| [agents.py](soundnotes/agents.py) · [grok_bridge.py](soundnotes/grok_bridge.py) | AI 助手、飞书及 Webhook 交接 |
| [tests/](tests/) | 转写恢复、桌面端、安装与服务交接测试 |

在已安装桌面版依赖的 Python 环境里，从仓库根目录运行 `python -m unittest discover -s tests`。在 macOS 上，桌面端测试需要随 GUI 依赖安装的钥匙串模块。

## 📚 更多文档与许可

[助手联动指南](CODEX_WORKFLOW.md) · [转写恢复与回归案例](docs/ASR-RECOVERY.md) · [配置示例](config.example.toml)

项目代码采用 [MIT 许可证](LICENSE)。Logo、第三方模型、FFmpeg 和推理运行时分别遵循各自的授权条款。
