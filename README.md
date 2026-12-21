<div align="center">

<img src="soundnotes/ui/logo.png" alt="SoundNotes logo" width="96">

# SoundNotes

**Turn lectures and videos into searchable transcripts, then make notes from the passages you need.**

![Desktop macOS + Windows](https://img.shields.io/badge/Desktop-macOS%20%2B%20Windows-275DB4)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3977AC)
![Audio FFmpeg](https://img.shields.io/badge/Audio-FFmpeg-16744A)
![ASR Qwen](https://img.shields.io/badge/ASR-Qwen-6247BB)
![License MIT](https://img.shields.io/badge/License-MIT-21834D)

**[Transcribe a recording](#start)** · [Download source ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip) · [Resume a job](docs/ASR-RECOVERY.md)

</div>

---

If a lecture spans two recordings, merge them in order and search the whole class at once. If you're working with separate interviews, keep one transcript per file. Open a transcript from the library to find a quote, copy a passage, or export the full text as TXT or Markdown.

> **Before you start** — You'll need Python 3.11+, FFmpeg, and a Qwen API key from Alibaba Cloud Model Studio (DashScope). SoundNotes extracts audio locally and **sends audio segments to the paid Qwen API**. You can use the interface in English or Simplified Chinese. Speech recognition is currently configured for **Chinese audio**.

## 🎬 Demo

![SoundNotes opens a photography lecture from the library, highlights a search term, and displays the export options](docs/media/demo.gif)

This walkthrough uses a fictional photography class in the Chinese interface. First, find the recording by filename. Then open the transcript and search for the word “light.” The transcript and timing are sample data.

## 🧭 How it works

```mermaid
flowchart LR
    A["Audio or video"] --> B["Local clips"]
    B --> C["Qwen API"]
    C --> D["Local transcript"]
    D --> E["Search or export"]
    D -->|Optional| F["AI notes or Feishu"]
```

## ✨ Features

| Task | What you can do |
| --- | --- |
| Transcribe a batch | Drop in or select MP3, WAV, M4A, FLAC, MP4, MOV, MKV, or WebM files. **Merge** combines the transcripts in queue order after all files finish. |
| Resume a long recording | SoundNotes saves each completed segment, retries unfinished segments after temporary failures, and reduces concurrency when the API limits requests. |
| Find a quote | Filter the library by filename or status. Open a transcript to search its contents, copy text, or export it. |
| Compare notes with the source | Keep the original transcript and AI notes as separate files. Optionally publish the notes to Feishu. |

<a name="start"></a>

## 🚀 Install and transcribe your first recording

[Download the source ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip), extract it, and open a terminal in the folder containing `pyproject.toml`. Check that `ffmpeg -version` works, or select the FFmpeg executable in **Settings** after launch.

### macOS

The desktop window uses the system WebKit framework. Create a virtual environment with Python 3.11 or later.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
.venv/bin/python -m soundnotes.gui
```

### Windows · PowerShell

Install the Microsoft Edge WebView2 Runtime if needed. These commands use the virtual environment's interpreter directly.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[gui]"
.\.venv\Scripts\python.exe -m soundnotes.gui
```

On either platform, run just the last command to reopen the app.

### Try a short Chinese recording

1. Open **Settings**, check the Qwen API endpoint, and enter your key. The default model is `qwen3-asr-flash`. See [config.example.toml](config.example.toml) for the defaults.
2. Drag in a short recording and click **Start transcription**. For multiple files, check their order and choose **Separate** or **Merge** before starting.
3. Open the transcript and search for a phrase you heard. Check names and technical terms, then choose **Export** to save TXT or Markdown.

> **If a job stops**, keep the original file and job folder. Use **Resume transcription** with the same recognition settings. Forcing a full rerun resubmits every segment and may incur additional charges. See [how recovery works](docs/ASR-RECOVERY.md).

## 📝 Turn a transcript into notes

You can export a transcript without using an assistant. To create notes, select an assistant in **Settings**, review the **AI prompt**, and use **Send to** on the transcript page.

**The default prompt requests publication to Feishu.** To save a Markdown file without publishing it, replace the prompt with something like this.

> Organize the lecture into Markdown notes by topic. Include one example from the transcript for each topic. List the assigned exercises at the end. Mark unclear passages as “Needs review.” Return Markdown only.

| Option | Requirements and result |
| --- | --- |
| Alma, Codex, or DeepSeek Harness | Install and configure the matching command-line tool locally. It receives the transcript and prompt. SoundNotes saves the returned notes as `ai-notes.md`. |
| Feishu document | Install and authorize `lark-cli`. SoundNotes creates a document when the prompt requests publication and the assistant returns a publish instruction. |
| Grok Bot | Configure your routine's webhook URL and key in **Settings**. SoundNotes shows submission status. Check Grok Bot for progress and results. |

## ⌨️ Command line and configuration

In an activated Python virtual environment, set `DASHSCOPE_API_KEY` to your Qwen key. Run the commands from the repository root. Skip the first line if the desktop package is installed and the second if you already have `config.toml`. Replace the example filename with your own path. **The last command calls the paid API.**

```sh
python -m pip install .
soundnotes init
soundnotes doctor
soundnotes transcribe "recording.mp4"
```

`doctor` checks FFmpeg and the configuration locally. It cannot verify the key's validity or remaining balance. On success, `transcribe` returns paths to `transcript.txt` and `transcript.md`.

<details>
<summary>Adjust upload size and concurrency for long recordings</summary>

The defaults are 60-second WAV segments and three concurrent requests. If upload speed is a bottleneck, try the settings below. Put them before the first section header such as `[api]` in `config.toml`. Edit existing keys in place.

```toml
chunk_seconds = 60
audio_codec = "opus"
opus_bitrate = 32
api_workers = 6
```

Opus requires FFmpeg with `libopus` support. Segment lengths range from 10 to 60 seconds and concurrency from 1 to 12 requests. Compare speed and accuracy on a short recording first. Changing the codec or segment length may create a new job.

</details>

## 🔒 Data and privacy

- **On your device** — Original files stay where they are. SoundNotes stores settings, job records, and transcripts in `.soundnotes/` under your home directory. Set `SOUNDNOTES_HOME` to use a different location.
- **Speech recognition** — FFmpeg extracts the audio from videos locally. Qwen receives the audio segments. The Mac app can store the key in Keychain. A key entered in the Windows app lasts for the current session.
- **Optional services** — An assistant or webhook receives the transcript and prompt. Publishing to Feishu writes notes to the cloud. Before processing a class, meeting, or interview, check that you can share the content with each selected service.

## 🧱 Development

| Path | Responsibility |
| --- | --- |
| [soundnotes/core.py](soundnotes/core.py) | Python and FFmpeg processing, Qwen requests, segment caching, and recovery |
| [soundnotes/gui.py](soundnotes/gui.py) · [ui/](soundnotes/ui/) | pywebview desktop app, batch queue, library, and transcript reader |
| [soundnotes/cli.py](soundnotes/cli.py) | Command-line entry point and local environment checks |
| [agents.py](soundnotes/agents.py) · [grok_bridge.py](soundnotes/grok_bridge.py) | Assistant, Feishu, and webhook integrations |
| [tests/](tests/) | Recovery, desktop, installation, and integration tests |

With the desktop dependencies installed, run `python -m unittest discover -s tests` from the repository root. On macOS, desktop tests use the Keychain module installed with the GUI dependencies.

## 📚 Documentation and licensing

[Assistant integration](CODEX_WORKFLOW.md) · [Recovery and regression cases](docs/ASR-RECOVERY.md) · [Example configuration](config.example.toml)

The code is available under the [MIT License](LICENSE). The logo, third-party models, FFmpeg, and inference runtimes retain their respective rights and licenses.
