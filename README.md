<div align="center">

<img src="soundnotes/ui/logo.png" alt="SoundNotes logo" width="88">

# SoundNotes

**Turn audio and video into searchable text. Find the words you want to remember.**

![Desktop macOS and Windows](https://img.shields.io/badge/Desktop-macOS%20%2B%20Windows-275DB4)
![Python 3.11 or later](https://img.shields.io/badge/Python-3.11%2B-3977AC)
![Qwen API and local MLX](https://img.shields.io/badge/Qwen-API%20%2F%20MLX-6247BB)
![MIT license](https://img.shields.io/badge/License-MIT-21834D)

**[Get started](#start)** · [Download source ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip) · [Watch the demo](#demo) · [Resume a job](docs/ASR-RECOVERY.md)

</div>

![The SoundNotes home screen in Simplified Chinese, with a drop zone for audio and video and a single recent entry for a two-part interview](docs/media/home.png)

An interview ran long and your recorder split it into two files. Drop both into SoundNotes, choose **Merge**, and search the entire conversation in one place. Each section keeps its filename so you can trace a quote back to the recording. For unrelated recordings, choose **Separate** to keep a transcript for each file.

SoundNotes currently recognizes **Chinese speech**. The desktop interface is available in English and Simplified Chinese.

<a id="demo"></a>

## Find a quote across two recordings

In this example, a guest describes the first ferry of the morning. A search for “汽笛” (ship’s whistle) finds two mentions, one in each half of the interview. Open **Export** to save the full conversation as Markdown or plain text.

![SoundNotes opens a merged interview from the library, finds two mentions of a ship’s whistle, and shows the export menu](docs/media/demo.gif)

*The recording names, transcript, and times are fictional. The walkthrough shows the reader and library, not transcription speed.*

| What you want to do | How it works |
| --- | --- |
| Import audio or video | Drag files onto the home screen or use the file picker. Supported formats include M4A, MP3, WAV, FLAC, MP4, MOV, MKV, and WebM. |
| Keep a batch together | **Merge** follows queue order. A completed batch gets one library entry. SoundNotes keeps the underlying transcripts on disk and preserves earlier independent entries. |
| Revisit a recording | **Recent** and **Library** show the local start date and time. Filter the library by name or status, then open a transcript to search the text. |
| Recover interrupted work | Completed segments are saved as they finish. Resume with the same file and recognition settings to reuse them. |
| Make notes | Copy or export the transcript, or send it to a configured assistant. The original transcript stays available. |

<a id="start"></a>

## Transcribe your first recording

[Download the source ZIP](https://github.com/AndreasChoii88/soundnotes/archive/refs/heads/main.zip), extract it, and open a terminal in the folder containing `pyproject.toml`. Install **Python 3.11 or later** and **FFmpeg**. Run `ffmpeg -version` to check your installation, or select the executable in **Settings**.

### 1. Choose a transcription engine

| Engine | Available on | What you need |
| --- | --- | --- |
| **Qwen API** · default | macOS and Windows | An Alibaba Cloud Model Studio (DashScope) API key. Audio segments and the transcription prompt go to the configured endpoint. Usage charges may apply. |
| **Local MLX** · experimental | Apple Silicon Macs | The optional MLX dependencies and a compatible Qwen3-ASR model folder. Recognition runs on the Mac without a Qwen API key. Model weights are not bundled. |

### 2. Install and open the desktop app

**macOS** uses the system WebKit framework. For local recognition, replace `".[gui]"` with `".[gui,local-mac]"` in the second command.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
.venv/bin/python -m soundnotes.gui
```

**Windows** uses the Microsoft Edge WebView2 Runtime. Install it if needed, then run these commands in PowerShell.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[gui]"
.\.venv\Scripts\python.exe -m soundnotes.gui
```

To open SoundNotes again, run just the last command from the same folder.

### 3. Configure the engine and try a short clip

1. Open **Settings**. For **Qwen API**, check the endpoint and enter your key. The default model is `qwen3-asr-flash`. For **Local MLX**, select the engine and enter the path to the model folder containing `config.json` and the `.safetensors` weights. Save your changes.
2. Drop in two short Chinese recordings. Check their order, choose **Merge**, and start the batch. FFmpeg extracts the audio locally before recognition begins.
3. Open **Library**. Look for one completed entry with the batch start time. Open it, search for a word you remember, and choose **Export** → **Markdown**. The file should contain both filenames and their text in queue order.

> **If a job stops**, keep the source file and job folder. Choose **Resume transcription** with the same settings. A forced rerun submits every segment again. In API mode, retries after a timeout can also incur charges. See [recovery behavior](docs/ASR-RECOVERY.md).

## Control processing and sharing

**On your computer.** Original media stays in place. Settings, job records, and transcripts live in `~/.soundnotes` by default. Set `SOUNDNOTES_HOME` to change the location. The trash button permanently deletes the selected job folder, including any notes saved there. Export anything you want to keep first.

**Recognition.** The Mac app can store API credentials in Keychain. A key entered in the Windows app lasts for the session. Local MLX processes segments in order and can pause between segments when macOS reports serious thermal pressure. Speed and accuracy depend on the model and hardware.

**Optional AI notes.** The transcription prompt guides speech recognition. The separate **AI prompt** goes to the assistant when you choose **Send to** on a completed transcript. An assistant can use cloud services even when you transcribed locally.

> **The default AI prompt requests publication to Feishu.** For a Markdown-only interview note, replace it before sending. For example, “Group the interview by topic. Include one direct quote per topic and flag uncertain names for review. Return Markdown only.”

| Destination | What happens |
| --- | --- |
| Alma, Codex, or DeepSeek Harness | Configure the corresponding command-line tool. It receives the transcript and prompt. SoundNotes saves the returned notes as `ai-notes.md`. |
| Feishu | Authorize `lark-cli`. SoundNotes creates a document when the prompt requests publication and the assistant returns a publish instruction. |
| Grok Bot | Configure a routine webhook and key. The webhook receives the transcript and prompt. SoundNotes shows submission status. Check Grok Bot for results. |

<details>
<summary>Command line and long-recording settings</summary>

In an activated virtual environment, install the package if needed. Skip `soundnotes init` if the desktop app has already created your configuration. For API mode, set `DASHSCOPE_API_KEY` in your environment before running the checks.

```sh
python -m pip install .
soundnotes init
soundnotes doctor
```

`doctor` checks paths and prerequisites locally. It cannot confirm API credit or key validity. The next command uses the configured engine and may incur API charges. Replace the filename with your own.

```sh
soundnotes transcribe "interview-01.m4a"
```

On success the CLI returns paths to `transcript.txt` and `transcript.md`. Use `--mode local` with the MLX runtime and model path configured on Apple Silicon.

API mode defaults to 60-second WAV segments and three concurrent requests. To reduce upload size, try the following top-level settings before the first section in `config.toml`. Edit existing keys in place.

```toml
chunk_seconds = 60
audio_codec = "opus"
opus_bitrate = 32
api_workers = 6
```

Opus needs FFmpeg with `libopus`. Segment length ranges from 10 to 60 seconds and concurrency from 1 to 12. SoundNotes lowers concurrency on rate limits. Try a short sample before changing settings for a long job. Changing the codec, segment length, or prompt can start a new job.

</details>

## Development

| Path | Responsibility |
| --- | --- |
| [core.py](soundnotes/core.py) | FFmpeg, Qwen API, local MLX, segment caching, and recovery |
| [gui.py](soundnotes/gui.py) · [ui/](soundnotes/ui/) | Desktop window, batch queue, history, and transcript reader |
| [cli.py](soundnotes/cli.py) | Command-line entry point and environment checks |
| [agents.py](soundnotes/agents.py) · [grok_bridge.py](soundnotes/grok_bridge.py) | Assistant, Feishu, and webhook integrations |

With the desktop dependencies installed, run `python -m unittest discover -s tests` from the repository root. The [tests](tests/) use fixtures and mocks for recognition. To check the UI manually, repeat the two-file example with **Separate** and confirm that both files have individual entries.

[Assistant integration](CODEX_WORKFLOW.md) · [Recovery guide](docs/ASR-RECOVERY.md) · [Example configuration](config.example.toml) · [MIT License](LICENSE)

The MIT license covers the project code. The logo, models, FFmpeg, and inference runtimes retain their respective rights and licenses.
