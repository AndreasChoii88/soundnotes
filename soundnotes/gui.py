"""Native desktop window; local assets only, no web service or hosted account."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time

from .core import SoundNotesError, atomic_text, check_backend, executable, load_config, save_json

JOB_ID = re.compile(r"[0-9a-f]{24}-[0-9a-f]{12}\Z")
MEDIA = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wmv", ".wma"}
HIDDEN = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class DesktopApi:
    def __init__(self, home):
        self._home = Path(home).resolve()
        self._window = None
        self._lock = threading.RLock()
        self._busy = False
        self._process = None
        self._selection = None
        self._job = None
        self._error = ""
        self._mode = load_config(self._home)["mode"]
        self._previews = {}
        try:
            language = json.loads((self._home / "preferences.json").read_text(encoding="utf-8")).get("language", "en")
        except (OSError, ValueError, AttributeError):
            language = "en"
        self._language = language if isinstance(language, str) and language in {"en", "zh-CN"} else "en"
        records = self._records()
        if records:
            self.select_job(records[0]["id"])

    def _records(self):
        records = []
        for path in (self._home / "jobs").glob("*/result.json"):
            if not JOB_ID.fullmatch(path.parent.name):
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                records.append({"id": path.parent.name, "name": Path(record["source"]).name,
                                "source": record["source"], "status": record["status"],
                                "mode": record.get("mode", "local"), "time": record.get("started_at", 0)})
            except (OSError, ValueError, KeyError):
                continue
        return sorted(records, key=lambda item: item["time"], reverse=True)[:100]

    def _job_dir(self, job_id):
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            raise SoundNotesError("Invalid transcription record.")
        directory = self._home / "jobs" / job_id
        if directory.is_symlink() or directory.resolve().parent != (self._home / "jobs").resolve():
            raise SoundNotesError("This record cannot be read.")
        return directory

    def _preview(self, path):
        key = str(path)
        if key in self._previews:
            return self._previews[key]
        info = {"poster": "", "duration": "", "exists": path.is_file()}
        if path.is_file():
            try:
                ffmpeg = executable(load_config(self._home).get("ffmpeg", "ffmpeg"))
                result = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(path),
                                         "-frames:v", "1", "-vf", "scale=640:-2", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"],
                                        capture_output=True, timeout=15, creationflags=HIDDEN)
                match = re.search(r"Duration: (\d+):(\d+):(\d+)", result.stderr.decode("utf-8", errors="replace"))
                if match:
                    h, m, s = map(int, match.groups())
                    info["duration"] = f"{h:02}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"
                if result.returncode == 0 and result.stdout.startswith(b"\xff\xd8"):
                    info["poster"] = "data:image/jpeg;base64," + base64.b64encode(result.stdout).decode("ascii")
            except (OSError, subprocess.TimeoutExpired, SoundNotesError):
                pass
        self._previews[key] = info
        return info

    def get_state(self):
        with self._lock:
            records = self._records()
            selection = self._selection
            job_id = self._job
            busy = self._busy
            error = self._error
            process = self._process
            mode = self._mode
        record, text, transcript = {}, "", ""
        if job_id:
            directory = self._job_dir(job_id)
            try:
                record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
                if (directory / "transcript.txt").is_file():
                    text = (directory / "transcript.txt").read_text(encoding="utf-8")
                    transcript = str(directory / "transcript.md")
            except (OSError, ValueError):
                pass
        progress = {"done": 0, "total": 0, "stage": "preparing"}
        if busy and process:
            for item in records:
                directory = self._job_dir(item["id"])
                try:
                    status = json.loads((directory / "result.json").read_text(encoding="utf-8"))
                    if status.get("pid") == process.pid:
                        progress = {"done": len(list((directory / "chunks").glob("chunk-*.txt"))),
                                    "total": status.get("chunk_count", 0), "stage": status["status"]}
                        break
                except (OSError, ValueError):
                    pass
        config = load_config(self._home)
        return {"language": self._language, "history": records, "job_id": job_id, "source": str(selection) if selection else "",
                "name": selection.name if selection else "", "preview": self._preview(selection) if selection else {},
                "text": text, "transcript": transcript, "record": record, "busy": busy, "error": error,
                "mode": mode, "progress": progress, "model": "Qwen3-ASR · 0.6B" if config.get("local", {}).get("engine") != "mlx" else "Qwen3-ASR · MLX",
                "api_ready": bool(os.environ.get(config.get("api", {}).get("key_env", "DASHSCOPE_API_KEY")))}

    def select_job(self, job_id):
        directory = self._job_dir(job_id)
        record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
            self._selection = Path(record["source"])
            self._job = job_id
            self._mode = record.get("mode", "local")
            self._error = ""
        return self.get_state()

    def choose_file(self):
        import webview
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                    file_types=("Video and audio (*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v;*.wav;*.mp3;*.m4a;*.aac;*.flac;*.ogg;*.opus;*.wmv;*.wma)",))
        if not paths:
            return None
        return self.select_file(paths[0])

    def select_file(self, value):
        path = Path(value).expanduser().resolve()
        if not path.is_file() or path.suffix.lower() not in MEDIA:
            raise SoundNotesError("Select an existing video or audio file.")
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
            self._selection, self._job, self._error = path, None, ""
        return self.get_state()

    def start(self, mode, force=False):
        if mode not in {"local", "api"}:
            raise SoundNotesError("Select a local model or API.")
        config = load_config(self._home)
        check_backend(config, mode)
        with self._lock:
            if self._busy:
                raise SoundNotesError("A transcription is already running.")
            if not self._selection or not self._selection.is_file():
                raise SoundNotesError("Import a recording first.")
            self._busy, self._mode, self._error = True, mode, ""
            source = str(self._selection)
        threading.Thread(target=self._run, args=(source, mode, bool(force)), daemon=True).start()
        return {"ok": True}

    def _run(self, source, mode, force):
        try:
            python = str(Path(sys.executable).with_name("python.exe")) if sys.platform == "win32" else sys.executable
            command = [python, "-m", "soundnotes", "--home", str(self._home), "transcribe", source, "--mode", mode]
            if force:
                command.append("--force")
            environment = os.environ.copy()
            environment["PYTHONUTF8"] = "1"
            with (self._home / "gui-process.log").open("a", encoding="utf-8") as log:
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log, env=environment,
                          creationflags=HIDDEN | subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
                          start_new_session=sys.platform != "win32")
                with self._lock:
                    self._process = process
                output, _ = process.communicate()
            result = json.loads(output.decode("utf-8"))
            with self._lock:
                if process.returncode or not result.get("ok"):
                    self._error = result.get("error", "Transcription failed. Check the log and retry.")
                else:
                    self._job = Path(result["result"]).parent.name
        except Exception as error:
            with self._lock:
                self._error = str(error)
        finally:
            with self._lock:
                self._busy = False
                self._process = None

    def get_settings(self):
        config = load_config(self._home)
        return {"mode": config["mode"], "ffmpeg": config.get("ffmpeg", "ffmpeg"),
                "engine": config.get("local", {}).get("engine", "torch"),
                "python": config.get("local", {}).get("python", sys.executable),
                "model_path": config.get("local", {}).get("model_path", ""),
                "url": config.get("api", {}).get("url", ""),
                "api_ready": bool(os.environ.get(config.get("api", {}).get("key_env", "DASHSCOPE_API_KEY")))}

    def set_language(self, language):
        if not isinstance(language, str) or language not in {"en", "zh-CN"}:
            raise SoundNotesError("Unsupported interface language.")
        with self._lock:
            save_json(self._home / "preferences.json", {"language": language})
            self._language = language
        return {"ok": True}

    def choose_setting(self, field):
        import webview
        if field not in {"python", "model_path", "ffmpeg"}:
            raise SoundNotesError("Invalid path setting.")
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
        kind = webview.FileDialog.FOLDER if field == "model_path" else webview.FileDialog.OPEN
        paths = self._window.create_file_dialog(kind, allow_multiple=False)
        return str(paths[0]) if paths else None

    def check_environment(self):
        config = load_config(self._home)
        executable(config.get("ffmpeg", "ffmpeg"))
        check_backend(config, config["mode"])
        return {"ok": True}

    def save_settings(self, values):
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for transcription to finish before changing settings.")
            old = load_config(self._home)
            mode = values.get("mode")
            engine = values.get("engine")
            if mode not in {"local", "api"} or engine not in {"torch", "mlx"}:
                raise SoundNotesError("Invalid mode or backend.")
            key_env = old.get("api", {}).get("key_env", "DASHSCOPE_API_KEY")
            config = {"mode": mode, "ffmpeg": str(values.get("ffmpeg", "")), "chunk_seconds": 60,
                      "local": {"engine": engine, "python": str(values.get("python", "")), "model_path": str(values.get("model_path", ""))},
                      "api": {"model": "qwen3-asr-flash", "url": str(values.get("url", "")), "key_env": key_env}}
            executable(config["ffmpeg"])
            key = str(values.get("key", "")).strip()
            old_key = os.environ.get(key_env)
            try:
                if key:
                    os.environ[key_env] = key
                check_backend(config, mode)
                quote = lambda value: json.dumps(value, ensure_ascii=False)
                lines = [f'mode = {quote(mode)}', f'ffmpeg = {quote(config["ffmpeg"])}', 'chunk_seconds = 60', '']
                for section in ("local", "api"):
                    lines.append(f"[{section}]")
                    lines.extend(f"{name} = {quote(value)}" for name, value in config[section].items())
                    lines.append("")
                atomic_text(self._home / "config.toml", "\n".join(lines))
            except BaseException:
                if old_key is None:
                    os.environ.pop(key_env, None)
                else:
                    os.environ[key_env] = old_key
                raise
            self._mode = mode
            self._previews.clear()
        return {"ok": True, "session_key": bool(key)}

    def export_text(self, extension="txt"):
        import webview
        if extension not in {"txt", "md"}:
            raise SoundNotesError("Only TXT and Markdown export are supported.")
        with self._lock:
            job = self._job
        if not job:
            raise SoundNotesError("Select a completed transcription first.")
        source = self._job_dir(job) / ("transcript." + extension)
        if not source.is_file():
            raise SoundNotesError("The transcript is not available yet.")
        path = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename="SoundNotes-transcript." + extension,
                                              file_types=(f"Transcript (*.{extension})",))
        if not path:
            return None
        destination = Path(path[0] if isinstance(path, (tuple, list)) else path)
        if destination.suffix.lower() not in {".txt", ".md"}:
            raise SoundNotesError("Use a .txt or .md file extension.")
        if destination.resolve() != source.resolve():
            destination.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        return {"path": str(destination)}

    def open_item(self, kind):
        if kind == "video":
            with self._lock:
                path = self._selection
            if not path or path.suffix.lower() not in MEDIA or not path.is_file():
                raise SoundNotesError("The original recording was moved or is unavailable.")
        elif kind == "folder" and self._job:
            path = self._job_dir(self._job)
        else:
            raise SoundNotesError("No result folder is available.")
        if sys.platform == "win32":
            os.startfile(str(path))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        return {"ok": True}

    def _closing(self):
        with self._lock:
            busy, process = self._busy, self._process
        if not busy:
            return True
        if not self._window.create_confirmation_dialog("Transcription running", "Closing interrupts this task. Completed chunks will be retained. Close the window?"):
            return False
        if not process:
            return False
        if process.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=HIDDEN)
            else:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            process.wait(timeout=10)
        for item in self._records():
            directory = self._job_dir(item["id"])
            record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            if record.get("pid") == process.pid and record.get("status") != "complete":
                record["status"] = "incomplete"
                save_json(directory / "result.json", record)
                (directory / ".lock").unlink(missing_ok=True)
        return True

    def _drop(self, event):
        try:
            files = event.get("dataTransfer", {}).get("files", [])
            paths = [item["pywebviewFullPath"] for item in files if item.get("pywebviewFullPath")]
            if not paths:
                raise SoundNotesError("Use Import file. This system did not provide a path for the dropped file.")
            state = self.select_file(paths[0])
            self._window.evaluate_js("setPage('workspace'); render(" + json.dumps(state, ensure_ascii=False) + ", true)")
        except Exception as error:
            self._window.evaluate_js("toast(" + json.dumps(str(error), ensure_ascii=False) + ")")

    def _loaded(self):
        from webview.dom import DOMEventHandler
        self._window.dom.document.events.drop += DOMEventHandler(self._drop, prevent_default=True)


def main():
    parser = argparse.ArgumentParser(description="SoundNotes desktop workspace")
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("SOUNDNOTES_HOME", str(Path.home() / ".soundnotes"))))
    args = parser.parse_args()
    home = args.home.expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    if not (home / "config.toml").exists():
        from .cli import init_config
        init_config(home)
    temp = home / "cache" / "webview-temp"
    temp.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = str(temp)
    import webview
    ui = Path(__file__).with_name("ui")
    html = (ui / "index.html").read_text(encoding="utf-8")
    html = html.replace("/*__STYLE__*/", (ui / "style.css").read_text(encoding="utf-8"))
    html = html.replace("/*__SCRIPT__*/", (ui / "app.js").read_text(encoding="utf-8"))
    html = html.replace("__LOGO__", "data:image/png;base64," + base64.b64encode((ui / "logo.png").read_bytes()).decode("ascii"))
    api = DesktopApi(home)
    window = webview.create_window("SoundNotes", html=html, js_api=api, width=1320, height=840,
                                   min_size=(1000, 660), background_color="#ffffff", text_select=True)
    api._window = window
    window.events.closing += api._closing
    window.events.loaded += api._loaded
    icon = ui / ("logo.ico" if sys.platform == "win32" else "logo.png")
    webview.start(private_mode=False, storage_path=str(home / "cache" / "webview"), icon=str(icon))


if __name__ == "__main__":
    main()
