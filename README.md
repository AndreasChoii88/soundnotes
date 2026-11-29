<p align="center"><img src="assets/logo.png" width="160" alt="SoundNotes logo"></p>
<h1 align="center">SoundNotes</h1>
<p align="center">课堂视频变文字，Codex / DeepSeek Harness 整理笔记，再写入飞书。</p>

SoundNotes 提供桌面工作台，也保留给 Codex / DeepSeek Harness 调用的命令行入口。转写使用千问 API。桌面版可将已完成的转写稿交给用户选定的 AI，并按 AI 提示词导入飞书。

**视频/音频 → FFmpeg → 分段中文转写 → 结果文件 → AI 助手总结 → 飞书 CLI**

## v0.5 桌面界面与双语切换

桌面界面采用 SoundNotes 英文设计稿的顶部导航、深蓝到冰蓝渐变背景，以及原文阅读工作区；原 Logo 保留。

- **Import / 导入**：选择或拖入视频/音频，打开转写工作区；最近一条记录可直接打开。
- **Library / 资料库**：读取真实转写记录，支持文件名搜索、按完成状态筛选及打开原文。源视频已移动时，已有原文仍可查看，预览会提示原文件不可用。
- **Settings / 设置**：配置千问 API 和 FFmpeg，检查已保存的环境配置，选择 AI 助手、编辑提示词，以及切换 English / 简体中文。
- **Transcript / 转写原文**：原文搜索、复制、TXT/Markdown 导出、打开文件夹与交给 AI；长文独立滚动。

语言切换即时生效，保存到数据目录的 preferences.json；关闭重开后保留。它只影响界面，不翻译转写稿、不修改模型/API配置。底层模型或操作系统提供的技术诊断、原生文件选择窗口可能仍使用其自身语言。

“Export audio / 导出音频”目前显示 Coming soon / 即将支持，尚未实现独立音频导出。点击「交给 AI」可开始整理，并根据提示词导入飞书。

## 程序 + AI 助手 skill 一起安装（v0.5）

下载并解压源码（或克隆仓库），安装 Python 3.11+，在项目目录运行：

Windows PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 --home "D:/SoundNotes/data" --app-dir "D:/SoundNotes/app"
```

macOS 终端：

```sh
sh ./install.command
```

两种入口都调用同一个跨平台安装器 `python install.py`。Mac 默认使用 `~/.soundnotes`；可用 `--home` 指定数据目录，`--app-dir` 指定独立 Python 环境。设置 `SOUNDNOTES_HOME` 也可改变默认数据目录。仅用命令行时加 `--cli-only`，跳过 GUI 依赖。

安装器安装程序、复制 `skills/soundnotes-class-notes` 到 `$CODEX_HOME/skills`（默认 `~/.codex/skills`），并生成本机 `runtime.json` 绑定。更新时保留已有配置，不重下模型；不同的旧 skill 内容备份为 `SKILL.md.previous`。不要把生成的 runtime.json 当作跨设备配置分享。路径以后变化时重新运行安装器。

### 选择 Codex、DeepSeek Harness 或同时安装

默认保留 Codex 安装行为。通过 `--agent` 选择技能目录：

```sh
python install.py --agent codex
python install.py --agent deepseek
python install.py --agent both
```

Windows 在 `install.ps1` 后追加相同参数；Mac 在 `sh ./install.command` 后追加相同参数。仍可组合 `--home`、`--app-dir` 和 `--cli-only`。两边共用同一程序环境和数据目录，无需重复部署 ASR 模型。

Codex 安装到 `$CODEX_HOME/skills`（默认 `~/.codex/skills`），DeepSeek Harness 安装到 `$DSH_HOME/skills`（默认 `~/.dsh/skills`）。每个安装副本都有自己的 runtime.json，指向同一个程序与数据目录。若 Harness 自定义了技能目录或关闭默认目录扫描，应将安装结果加入其技能目录配置；不要把 Codex 安装路径误当成 Harness 默认路径。

Harness 中提供视频路径后说：

> 使用 soundnotes-class-notes，把这个课堂视频整理成笔记并存入我的飞书。

确认会话启用了本地文件读取、shell 和技能工具，允许访问媒体文件、程序环境及数据目录。沙箱或远程运行时需显式提供可达的文件和执行环境，不需要关闭沙箱。飞书身份仍属于登录 CLI 的本人，与助手选用哪个模型无关。先确认技能列表可见 soundnotes-class-notes；必要时打开新会话。

Harness 总结使用它自身配置的模型/额度，Codex 总结使用 Codex 的额度；SoundNotes 不额外调用总结 API。首次授权、联网查证和宿主命令权限仍依赖使用者的环境。

### 首次准备

- **FFmpeg**：先用 `ffmpeg -version` 确认可用，或在 SoundNotes 设置中填写已安装的 FFmpeg 路径。Mac 可通过自己的 Homebrew 安装 `ffmpeg`；Windows 可通过系统包管理器或官方发行渠道安装。
- **ASR**：配置千问 API 接口地址和 Key。安装器不会发起收费请求。
- **飞书**：需要 Node.js/npm，执行 `npm install -g @larksuite/cli`；已有 CLI 则直接复用。用 `lark-cli auth status --json --verify` 检查自己的身份；首次应用配置和授权按 `lark-cli config init --help`、`lark-cli auth login --help` 及官方指引完成。不要复制别人的登录凭据。
- **AI 助手**：需要安装 Codex 或 DeepSeek Harness，并配置自己的模型/账号。安装 skill 后打开新对话，让它重新发现技能。

### 打开图形工作台

安装器会输出本机解释器与数据目录；新安装的独立环境不会自动加入系统 PATH。使用对应解释器启动 GUI（仅限未使用 `--cli-only` 的安装）：

Windows，使用上述 D 盘示例路径：

```powershell
& "D:/SoundNotes/app/Scripts/pythonw.exe" -I -m soundnotes.gui --home "D:/SoundNotes/data"
```

Mac，默认路径：

```sh
~/.soundnotes/app/bin/python -I -m soundnotes.gui --home ~/.soundnotes
```

### 一句话联动

在 Codex 或 DeepSeek Harness 中提供课堂视频的实际路径：

> 使用 $soundnotes-class-notes，把这个视频整理成课堂笔记并存入我的飞书。

当前助手会从 skill 旁的 runtime.json 找到程序，检查配置，调用转写，读取完整原文，按五类内容整理，必要时联网核实，再通过飞书 CLI 创建文档并回查。也可以直接提供已有转写文件，跳过 ASR。

正文五类为核心知识点、深度解析、实操步骤、案例分析、重点总结：有原文依据才写，不凑结构。联网补充统一放文末，正文保留标注。

**运行边界**：这是 Codex / DeepSeek Harness 内的联动，不是 GUI 中独立运行的自动总结机器人。总结会消耗当前助手所用模型的 token；转写 API 按服务商计费。飞书首次登录与授权仍由使用者本人完成。

源码可以在其他机器上重新安装。每位使用者需按本页说明准备运行环境，并自行配置千问 API Key，以及可选的飞书授权。

## 功能

- 支持 Windows / macOS 的命令行流程；路径含空格、中文也能处理。
- 千问 Qwen3-ASR-Flash API。失败后可以从已完成的分段继续。
- 音频按段并发转写，每段完成即保存，失败可续跑。送给千问前，短于 2 秒的分段会补静音。
- 同一文件、同一配置已完成时直接返回结果，不重复识别。
- 标准输出只有简短 JSON；原文在 UTF-8 文本/Markdown 文件中，无时间戳。
- 模型、日志、录音和 API Key 不打进开源仓库。临时音频成功后自动清理。

## 安装

### 桌面工作台（v0.2）

```shell
python -m pip install ".[gui]"
soundnotes-gui
```

也可以用 `python -m soundnotes.gui --home "/path/to/data"` 启动。与 CLI 共用配置和历史，不重复下载模型。

图形窗口提供：导入/拖入媒体文件、查看最近转写、实际视频预览图与系统播放器入口、转写进度、完整原文阅读、关键词搜索、复制全文、TXT/Markdown 导出、打开结果文件夹，以及配置设置。

原文不会自动润色或改写；转写完成后点击「交给 AI」，即可让设置里选定的助手处理转写稿。API 模式会明确标出按量计费，重新转写需要确认。macOS 上，在设置中保存的 API Key 会写入钥匙串，下次启动时按当前接口地址读取。其他平台的界面密钥仅在当前进程内有效。密钥不会写入 TOML。

Windows 使用系统 WebView2 组件，Mac 使用 WebKit。界面可在本机窗口运行，不依赖外部网站。配置、历史和 WebView 缓存都保存在所选数据目录中。Windows 上优先用 `pythonw -m soundnotes.gui` 启动，可避免弹出终端。

### 命令行

需要 Python 3.11+，以及可运行的 FFmpeg。模型运行环境与 SoundNotes 分开配置，不需要重复下载模型。

```shell
python -m pip install .
soundnotes init
```

也可以不安装，在仓库目录用 `python -m soundnotes` 代替 `soundnotes`。

`init` 会返回配置文件位置。默认数据目录是 `~/.soundnotes`；为避免占 C 盘，Windows 用户可先把 `SOUNDNOTES_HOME` 环境变量设到 D 盘，或者每次传 `--home`：

```shell
soundnotes --home "D:/软件/SoundNotes/data" init
```

`init` 不覆盖已有配置。参考 [config.example.toml](config.example.toml) 编辑本机配置。

### 桌面版 AI 接入

「设置」里可选 Alma、Codex、DeepSeek Harness 或 Grok Bot，并分别编辑转写提示词和 AI 提示词。转写提示词默认来自 SoundNotes 转写轻校订 skill，作为识别上下文发送给千问 ASR。AI 提示词在交接时作为单独的用户指令提交。

Alma、Codex、DeepSeek Harness 使用本机的命令行入口。Alma 本地服务停用时，macOS 版 SoundNotes 会尝试在后台启动 Alma。选择 Grok Bot 时，请在设置中填写 Grok Bot 例行任务的地址（POST to）和密钥：从自己的 Grok Bot 例行任务中复制这两项。密钥保存在 macOS 钥匙串，请当密码保管，不要粘贴到聊天里。把转写稿交给 Grok Bot 后，SoundNotes 会把稿子和提示词发送到该例行任务，Grok Bot 在对话中按例行任务和提示词处理。SoundNotes 不会在本地整理稿子，也不会在这条路径上调用飞书 CLI。HTTP 200 只表示例行任务已开始，不表示整理已经完成。一般不用填写自定义接入程序路径；只有要改用自己的接入程序时，才在高级选项中填写可执行文件的绝对路径。

结果页可打开 AI 生成的 Markdown 和已成功导入的飞书文档。编辑后的提示词在下一次对应任务使用。处理期间仍可查看原稿。

### 千问 API

在桌面版设置中填写接口地址和 API Key。命令行从 `DASHSCOPE_API_KEY` 环境变量读取 Key。配置文件只保存接口地址和环境变量名。

API 使用支持本地音频 Base64 的 `qwen3-asr-flash`，每段通过 HTTPS 发送；**它不是需要异步任务处理的 `qwen3-asr-flash-filetrans`**。这样不强制要求用户额外准备 OSS 公网文件链接。

不同地域的 Key 和 URL 必须匹配。支持把 URL 换成阿里云业务空间专属的 `/compatible-mode/v1/chat/completions` 地址。API 只转写，不总结。

## 使用

```shell
soundnotes doctor
soundnotes transcribe "/path/to/课堂视频.mp4"
soundnotes transcribe "/path/to/课堂视频.mp4" --mode api
```

命令行默认使用千问 API。`doctor` 检查 FFmpeg 路径、接口设置和 API Key 是否存在。

成功返回示例：

```json
{"ok":true,"cached":false,"result":".../result.json","transcript":".../transcript.md","text":".../transcript.txt","chunks":20,"characters":10240}
```

当前助手只需读取 `transcript` 指向的文件，再按照 [CODEX_WORKFLOW.md](CODEX_WORKFLOW.md) 整理并导入飞书。程序不会把整份转写稿重复输出到终端。

进度在 stderr；FFmpeg 和模型详细日志在任务目录的 `process.log`。失败退出码为 1，中断为 130。原始视频不修改。

### 文件及断点

每个任务在数据目录 `jobs/<视频内容指纹>-<配置指纹>/` 下，包含：

- `transcript.txt` / `transcript.md`：转写原文，不是课堂笔记。
- `chunks/`：已完成分段的文本，用于断点续跑。
- `result.json`：状态、原视频路径和结果位置。
- `process.log`：模型/媒体处理日志，可能含本地路径，应视为私人数据。
- `audio/`：临时分段，成功后删除；`--keep-audio` 可明确保留。

断点是自动的：修复失败原因后重跑原命令，已成功分段不会重复调用 API。对已完成任务重跑直接使用缓存。改变模型或其他相关配置会产生新任务。

如进程被系统强制终止，可能留下 `.lock`。先确认对应进程确实已退出，再处理该任务目录中的锁文件，不要删除正在运行的锁。

## 目前的边界

- 手机远距离录音可能丢失术语；不承诺“无损”“百分之百准确”。应抽查实际课程样本。
- 不读 PPT、白板、画面或操作演示；老师没有说出的画面内容不会进入笔记。
- 60 秒硬分段可能在边界处断句；未实现降噪、说话人分离或自动补全文字。
- API 超时后是否已收费可能无法确定，因此不会自动重试；手动重跑失败段可能再次计费。
- 只有在结果页点击交接按钮才会开始 AI 处理。需要导入飞书时，使用本机已授权的飞书 CLI。
- FFmpeg 需另行安装。

## 开发与 GitHub

```shell
python -m unittest discover -s tests -v
python -m pip wheel . --no-deps
```

单元测试不调用付费 API，也不下载模型。测试覆盖请求格式、失败和断点恢复。

发布源码时，请将运行数据目录、模型权重、密钥、音视频和转写导出保存在发布目录之外。代码采用 MIT 许可。Logo 和第三方运行库遵循各自的许可。

参考：[Qwen 官方模型](https://github.com/QwenLM/Qwen3-ASR)、[千问 API](https://help.aliyun.com/zh/model-studio/qwen-asr-api-reference)、[飞书 CLI](https://github.com/larksuite/cli)。
