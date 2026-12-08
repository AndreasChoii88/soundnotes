# SoundNotes

**音频、视频转文字。** 导入录音或视频，SoundNotes 会提取音轨，调用千问语音识别生成转写稿。你可以在桌面窗口查看、搜索和复制文字，也可以导出为 TXT 或 Markdown。

## 主要功能

- **导入音视频**：支持拖放、多选，常见格式包括 MP3、WAV、M4A、FLAC、MP4、MOV、MKV 和 WebM。
- **批量转写**：多文件可分别生成转写稿，也可按队列顺序合并成一份。
- **进度和断点续转**：长录音分段并发处理，已完成的分段会保存。以相同文件和转写配置重试时，可以接着未完成的部分继续。
- **转写资料库**：回看历史原文，按文件名搜索或按状态筛选。转写稿支持全文搜索、复制和导出，原始音视频保留在原位置。
- **AI 后处理**：可将已完成的转写稿交给 AI 整理，并按需将结果导入飞书。原始转写稿和 AI 整理结果分别保存。

## 安装

从源码安装需要 **Python 3.11 或更新版本**、**FFmpeg** 和自己的**千问百炼 API Key**。Windows 的桌面窗口使用 Microsoft Edge WebView2 Runtime，macOS 使用系统 WebKit。

解压源码或克隆仓库后，在项目目录运行：

**macOS**

```sh
python3 -m pip install ".[gui]"
python3 -m soundnotes.gui
```

**Windows**

```powershell
py -3 -m pip install ".[gui]"
py -3 -m soundnotes.gui
```

## 开始转写

1. 打开「设置」，填写千问 API 接口地址和 Key。FFmpeg 已加入 PATH 时可保留默认值，也可以在设置里选择它的可执行文件。
2. 拖入或选择音频、视频。导入多个文件时，选择「分开」或「合并」，再点击「开始转写」。
3. 转写完成后，在原文页查看、搜索、复制或导出。已有任务可以从「资料库」打开。

当前转写请求按中文识别，桌面界面可切换简体中文和 English。转写时，处理后的音频分段会发送给千问 API，并按服务商规则计费。转写稿和任务记录默认保存在 `~/.soundnotes`，可用 `SOUNDNOTES_HOME` 指定其他目录。

需要减少上传量时，可以在 `config.toml` 顶层设置 `audio_codec = "opus"`、`opus_bitrate = 32` 和 `api_workers = 6`。SoundNotes 会先在本机压缩音频，再由千问 API 转写；遇到接口限流会自动降低并发并保留已完成分段。默认配置仍使用 WAV 和 3 路并发，实际速度与识别结果取决于录音、网络和接口负载。

## AI 整理与飞书

转写完成后可以直接导出原文。需要整理时，在「设置」里选择 AI 助手并编辑「AI 提示词」，再从原文页发起交接。

- **Alma、Codex、DeepSeek Harness**：通过本机已配置的命令行工具处理。整理结果保存为 Markdown；如果提示词要求导入飞书，SoundNotes 使用已授权的 `lark-cli` 新建文档。
- **Grok Bot**：可通过自己配置的例行任务 Webhook 接收转写稿和提示词。SoundNotes 显示提交状态，处理进度和结果在 Grok Bot 里查看。

## 命令行

只使用命令行时，在项目目录运行以下命令。先将自己的 Key 设为 `DASHSCOPE_API_KEY` 环境变量；如需改接口，可参考 [config.example.toml](config.example.toml)。

```sh
python -m pip install .
soundnotes init
soundnotes doctor
soundnotes transcribe "recording.mp4"
```

`doctor` 只做本地配置检查。转写完成后，命令会返回结果文件路径，正文保存为 TXT 和 Markdown。

## 许可证

项目代码采用 [MIT 许可证](LICENSE)。
