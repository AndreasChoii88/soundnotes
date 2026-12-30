"""Native desktop window; local assets only, no web service or hosted account."""
import argparse
import base64
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import shutil
import signal
import subprocess
import sys
import threading
import time

from .agents import AGENTS, DEFAULT_AI_PROMPT, agent_command, process_notes
from .core import SoundNotesError, atomic_text, check_backend, executable, load_config, save_json
from .grok_bridge import KEYCHAIN_ENDPOINT as GROK_WEBHOOK_KEYCHAIN, normalize_webhook_token

JOB_ID = re.compile(r"[0-9a-f]{24}-[0-9a-f]{12}\Z")
AUDIO = frozenset((".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aif", ".aiff", ".caf", ".m4b"))
VIDEO = frozenset((".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv"))
MEDIA = AUDIO | VIDEO
HIDDEN = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


KEYCHAIN_SERVICE = "SoundNotes Qwen ASR"


def _keychain_query(home, endpoint):
    import Security

    account = hashlib.sha256(f"{home}\n{endpoint}".encode("utf-8")).hexdigest()
    return {Security.kSecClass: Security.kSecClassGenericPassword,
            Security.kSecAttrService: KEYCHAIN_SERVICE, Security.kSecAttrAccount: account}


def _read_keychain(home, endpoint):
    if sys.platform != "darwin" or not endpoint:
        return ""
    import Security

    query = _keychain_query(home, endpoint)
    query.update({Security.kSecReturnData: True, Security.kSecMatchLimit: Security.kSecMatchLimitOne})
    status, data = Security.SecItemCopyMatching(query, None)
    if status == Security.errSecSuccess:
        return bytes(data).decode("utf-8")
    if status == Security.errSecItemNotFound:
        return ""
    raise SoundNotesError(f"Cannot read the SoundNotes key from macOS Keychain ({status}).")


def _save_keychain(home, endpoint, key):
    import Security

    query = _keychain_query(home, endpoint)
    data = {Security.kSecValueData: key.encode("utf-8")}
    status, _ = Security.SecItemAdd(query | data, None)
    if status == Security.errSecDuplicateItem:
        status = Security.SecItemUpdate(query, data)
    if status != Security.errSecSuccess:
        raise SoundNotesError(f"Cannot save the SoundNotes key to macOS Keychain ({status}).")


def _job_may_be_running(directory, lock):
    # The CLI may have acquired the lock just before updating result.json.
    try:
        if sys.platform == "win32" or time.time() - lock.stat().st_mtime < 30:
            return True
        record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        pid = record.get("pid")
        if type(pid) is int and pid > 0:
            os.kill(pid, 0)
            return True
        return record.get("status") in {"extracting", "transcribing"}
    except (ProcessLookupError, FileNotFoundError):
        return False
    except (OSError, ValueError, AttributeError, OverflowError):
        return True


def _run_key(record):
    # The job directory is reused when the same audio is transcribed again.
    return [record.get("started_at"), record.get("finished_at"), record.get("pid")]


@lru_cache(maxsize=512)
def _same_section(parent, child, label, parent_mtime, child_mtime):
    # Cache only the boolean, not the user's transcripts.
    text = child.read_text(encoding="utf-8").strip()
    return bool(text) and f"\n\n{label}\n\n{text}\n\n" in (
        "\n\n" + parent.read_text(encoding="utf-8").strip() + "\n\n"
    )


def _history_children(jobs, manifests):
    hidden = set()
    by_source = {}
    for key, rec in manifests.items():
        if rec["status"] == "complete" and not rec.get("merged"):
            by_source.setdefault(rec["source"], []).append(key)
    for key, rec in manifests.items():
        if not rec.get("merged") or rec["status"] != "complete":
            continue
        parent = jobs / key / "transcript.txt"
        if not parent.is_file():
            continue
        if "child_runs" in rec:
            children = rec["child_runs"]
            if isinstance(children, dict):
                for child, run in children.items():
                    item = manifests.get(child)
                    if (item and not item.get("merged") and item["status"] == "complete"
                            and _run_key(item) == run):
                        hidden.add(child)
            continue
        # Older versions did not record child IDs. A pre-existing cached
        # transcript predates the merge and must keep its own history row.
        start, end = rec.get("started_at"), rec.get("finished_at")
        if not (type(start) is int and type(end) is int and 0 < start <= end):
            continue
        sources = rec.get("sources")
        if not isinstance(sources, list):
            continue
        for source in sources:
            if not isinstance(source, str):
                continue
            candidates = []
            for child in by_source.get(source, ()):
                item = manifests[child]
                first, last, _ = _run_key(item)
                if (item.get("mode") != rec.get("mode") or type(first) is not int
                        or type(last) is not int or not start <= first <= last <= end):
                    continue
                path = jobs / child / "transcript.txt"
                try:
                    label = " ".join(Path(source).name.splitlines())
                    if _same_section(parent, path, label, parent.stat().st_mtime_ns, path.stat().st_mtime_ns):
                        candidates.append(child)
                except (OSError, UnicodeError):
                    continue
            if len(candidates) == 1:
                hidden.add(candidates[0])
    # Explicitly importing a cached child in separate mode makes it independent.
    for child in tuple(hidden):
        marker = jobs / child / "standalone.json"
        try:
            if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")) == _run_key(manifests[child]):
                hidden.remove(child)
        except (OSError, ValueError):
            continue
    return hidden


class DesktopApi:
    def __init__(self, home):
        self._home = Path(home).resolve()
        self._window = None
        self._lock = threading.RLock()
        self._busy = False
        self._active_merge = None
        self._agent_jobs = set()
        self._closing_requested = False
        self._batch = []
        self._process = None
        self._selection = None
        self._job = None
        self._error = ""
        config = load_config(self._home)
        api = config.get("api", {})
        self._key_endpoint = api.get("url", "")
        self._api_key = os.environ.get(api.get("key_env", "DASHSCOPE_API_KEY"), "")
        self._keychain_error = ""
        if not self._api_key:
            try:
                self._api_key = _read_keychain(self._home, self._key_endpoint)
            except SoundNotesError as error:
                self._keychain_error = str(error)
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
        records, manifests = [], {}
        jobs = self._home / "jobs"
        for path in jobs.glob("*/result.json"):
            if not JOB_ID.fullmatch(path.parent.name) or path.parent.is_symlink():
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(record, dict) or not isinstance(record.get("source"), str):
                    continue
                status = record["status"]
                manifests[path.parent.name] = record
                if status in {"extracting", "transcribing"}:
                    if not _job_may_be_running(path.parent, path.with_name(".lock")):
                        status = "incomplete"
                records.append({"id": path.parent.name, "name": record.get("name") or Path(record["source"]).name,
                                "source": record["source"], "status": status,
                                "kind": "audio" if Path(record["source"]).suffix.lower() in AUDIO else "video",
                                "mode": record.get("mode", "local"), "time": record.get("started_at", 0)})
            except (OSError, ValueError, KeyError):
                continue
        hidden = _history_children(jobs, manifests)
        visible = (item for item in records if item["id"] not in hidden)
        return sorted(visible, key=lambda item: item["time"], reverse=True)[:100]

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
        is_audio = path.suffix.lower() in AUDIO
        info = {"poster": "", "duration": "", "exists": path.is_file(),
                "kind": "audio" if is_audio else "video"}
        if info["exists"]:
            try:
                ffmpeg = executable(load_config(self._home).get("ffmpeg", "ffmpeg"))
                # Audio previews probe the duration without decoding a cover image or playing the file.
                output = (
                    ["-map", "0:a:0", "-t", "0", "-f", "null", "-"]
                    if is_audio
                    else ["-frames:v", "1", "-vf", "scale=640:-2", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"]
                )
                result = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(path), *output],
                                        capture_output=True, timeout=15, creationflags=HIDDEN)
                match = re.search(r"Duration: (\d+):(\d+):(\d+)", result.stderr.decode("utf-8", errors="replace"))
                if match:
                    h, m, s = map(int, match.groups())
                    info["duration"] = f"{h:02}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"
                if not is_audio and result.returncode == 0 and result.stdout.startswith(b"\xff\xd8"):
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
            batch = [item.copy() for item in self._batch]
            active_merge = self._active_merge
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
        progress = {"job_id": None, "done": 0, "total": 0, "stage": "preparing"}
        if not busy and record.get("status") == "incomplete":
            if not error and isinstance(record.get("error"), str):
                error = record["error"]
            progress = {"job_id": job_id,
                        "done": len(list((self._job_dir(job_id) / "chunks").glob("chunk-*.txt"))),
                        "total": record.get("chunk_count", 0), "stage": "incomplete"}
        if busy and process:
            for item in records:
                directory = self._job_dir(item["id"])
                try:
                    status = json.loads((directory / "result.json").read_text(encoding="utf-8"))
                    if status.get("pid") == process.pid:
                        progress = {"job_id": item["id"],
                                    "done": len(list((directory / "chunks").glob("chunk-*.txt"))),
                                    "total": status.get("chunk_count", 0), "stage": status["status"]}
                        if isinstance(status.get("retry"), dict):
                            progress["retry"] = status["retry"]
                        break
                except (OSError, ValueError):
                    pass
        config = load_config(self._home)
        workflow = config["workflow"]
        agent = workflow.get("agent", "alma")
        ai_result = self._agent_result(job_id)
        return {"agent": agent, "ai_result": ai_result, "active_merge": active_merge,
                "ai_current": ai_result.get("prompt_hash") == self._agent_signature(workflow, record),
                "language": self._language, "history": records, "job_id": job_id, "source": str(selection) if selection else "",
                "name": record.get("name") or (selection.name if selection else ""),
                "preview": self._preview(selection) if selection and not record.get("merged") else {},
                "text": text, "transcript": transcript, "record": record, "busy": busy, "error": error,
                "mode": config["mode"], "progress": progress, "batch": batch,
                "local_ready": self._local_ready(config),
                "api_ready": bool(self._key_for(config)),
                "keychain_supported": sys.platform == "darwin", "keychain_error": self._keychain_error}

    def select_job(self, job_id):
        directory = self._job_dir(job_id)
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
            record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            self._batch = []
            self._selection = Path(record["source"])
            self._job = job_id
            self._error = ""
        return self.get_state()

    def delete_job(self, job_id):
        directory = self._job_dir(job_id)
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
            if self._agent_result(job_id).get("status") in {"running", "publishing"}:
                raise SoundNotesError("Wait for the AI task to finish.")
            if not (directory / "result.json").is_file():
                raise SoundNotesError("This transcription record no longer exists.")
            lock = directory / ".lock"
            try:
                descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                if _job_may_be_running(directory, lock):
                    raise SoundNotesError("This record is still being processed.")
                reserved = False
            else:
                os.close(descriptor)
                reserved = True
            # Detach the locked directory so a retry cannot write into it during deletion.
            deleting = directory.with_name(f".deleting-{job_id}-{token_hex(4)}")
            try:
                directory.rename(deleting)
            except OSError:
                if reserved:
                    lock.unlink(missing_ok=True)
                raise
            try:
                shutil.rmtree(deleting)
            except OSError:
                if not directory.exists():
                    deleting.rename(directory)
                    if reserved:
                        lock.unlink(missing_ok=True)
                raise
            if self._job == job_id:
                self._job = None
                self._selection = None
                self._batch = []
                self._error = ""
            else:
                self._batch = [item for item in self._batch if item.get("job_id") != job_id]
        return self.get_state()

    @staticmethod
    def _agent_signature(workflow, record):
        fields = [workflow.get("agent", "alma"), workflow.get("ai_prompt", DEFAULT_AI_PROMPT),
                  record.get("finished_at")]
        return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).hexdigest()

    def _agent_result(self, job_id):
        if not job_id:
            return {}
        directory = self._job_dir(job_id)
        try:
            result = json.loads((directory / "ai-result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {}
        with self._lock:
            if job_id in self._agent_jobs and result.get("status") not in {"running", "publishing"}:
                return {"status": "running"}
        if result.get("status") in {"running", "publishing"}:
            pid = result.get("pid")
            try:
                if type(pid) is not int or pid <= 0 or (pid == os.getpid() and job_id not in self._agent_jobs):
                    raise ProcessLookupError()
                if sys.platform != "win32":
                    os.kill(pid, 0)
            except ProcessLookupError:
                publishing = result["status"] == "publishing"
                result["status"] = "publication_unconfirmed" if publishing else "failed"
                result["error"] = ("Feishu creation could not be confirmed. Check Feishu before retrying."
                                   if publishing else "The AI task was interrupted.")
            except PermissionError:
                pass
        return result

    def start_agent(self, job_id):
        directory = self._job_dir(job_id)
        with self._lock:
            if self._busy or job_id in self._agent_jobs:
                raise SoundNotesError("Wait for the current task to finish.")
            record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            if record.get("status") != "complete" or not (directory / "transcript.md").is_file():
                raise SoundNotesError("Finish transcription before handing it to AI.")
            config = load_config(self._home)
            workflow = config["workflow"]
            agent = workflow.get("agent", "alma")
            prompt = workflow.get("ai_prompt", DEFAULT_AI_PROMPT)
            if not prompt.strip():
                raise SoundNotesError("Enter an AI prompt in Settings first.")
            previous = self._agent_result(job_id)
            signature = self._agent_signature(workflow, record)
            if previous.get("status") in {"running", "publishing", "publication_unconfirmed"}:
                raise SoundNotesError(previous.get("error") or "An AI task is already running.")
            if previous.get("status") == "complete" and previous.get("prompt_hash") == signature:
                return {"ok": True}
            command = agent_command(agent, workflow.get("grok_path", ""))
            environment = self._worker_environment(config, "")
            environment["PATH"] = os.pathsep.join([str(Path.home() / ".local/bin"), environment.get("PATH", "")])
            if agent == "grok":
                webhook_url = str(workflow.get("grok_webhook_url", "")).strip()
                if webhook_url:
                    environment["SOUNDNOTES_GROK_WEBHOOK_URL"] = webhook_url
                webhook_token = normalize_webhook_token(_read_keychain(self._home, GROK_WEBHOOK_KEYCHAIN))
                if webhook_token:
                    environment["SOUNDNOTES_GROK_WEBHOOK_TOKEN"] = webhook_token
            name = record.get("name") or Path(record["source"]).stem
            save_json(directory / "ai-result.json", {"status": "running", "agent": agent, "pid": os.getpid()})
            self._agent_jobs.add(job_id)
            threading.Thread(target=self._run_agent, args=(job_id, agent, command, prompt, directory, name,
                                                           environment, signature), daemon=True).start()
        return {"ok": True}

    def _run_agent(self, job_id, agent, command, prompt, directory, name, environment, signature):
        try:
            result = process_notes(agent, command, prompt, directory, name, environment)
            result["prompt_hash"] = signature
            save_json(directory / "ai-result.json", result)
        finally:
            with self._lock:
                self._agent_jobs.discard(job_id)

    def open_agent_result(self, kind, job_id):
        result = self._agent_result(job_id)
        if kind == "markdown" and result.get("markdown"):
            target = self._job_dir(job_id) / "ai-notes.md"
            if not target.is_file():
                raise SoundNotesError("The Markdown file is unavailable.")
            target = str(target)
        elif kind == "feishu" and result.get("feishu_url"):
            target = result["feishu_url"]
        else:
            raise SoundNotesError("This result is not available.")
        if sys.platform == "win32":
            os.startfile(target)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", target])
        return {"ok": True}

    def choose_file(self, kind="media"):
        import webview
        filters = {
            "media": ("Video and audio", "视频和音频", MEDIA),
            "audio": ("Audio", "音频", AUDIO),
            "video": ("Video", "视频", VIDEO),
        }
        if kind not in filters:
            raise SoundNotesError("Select a supported media type.")
        english, chinese, extensions = filters[kind]
        label = chinese if self._language == "zh-CN" else english
        patterns = ";".join("*" + extension for extension in sorted(extensions))
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                               file_types=(f"{label} ({patterns})",))
        if paths:
            return self.select_files(paths)

    def select_file(self, value):
        return self.select_files([value])

    def select_files(self, values):
        if not isinstance(values, (list, tuple)) or not values or any(not isinstance(value, str) for value in values):
            raise SoundNotesError("Select one or more video or audio files.")
        paths = list(dict.fromkeys(Path(value).expanduser().resolve() for value in values))
        for path in paths:
            if not path.is_file() or path.suffix.lower() not in MEDIA:
                raise SoundNotesError(f"Unsupported or missing media file: {path.name}")
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
            self._batch = [{"source": str(path), "name": path.name, "status": "pending", "error": ""}
                           for path in paths] if len(paths) > 1 else []
            self._selection, self._job, self._error = paths[0], None, ""
        return self.get_state()

    def _key_for(self, config):
        return self._api_key if config.get("api", {}).get("url", "") == self._key_endpoint else ""

    def _local_ready(self, config):
        try:
            check_backend(config, "local")
            return True
        except SoundNotesError:
            return False

    def _worker_environment(self, config, key):
        environment = os.environ.copy()
        name = config.get("api", {}).get("key_env", "DASHSCOPE_API_KEY")
        environment.pop(name, None)
        if key:
            environment[name] = key
        environment["PYTHONUTF8"] = "1"
        return environment

    def start(self, mode, force=False, output="separate"):
        if mode not in {"api", "local"}:
            raise SoundNotesError("Choose Qwen API or local MLX transcription.")
        if output not in ("separate", "merge"):
            raise SoundNotesError("Select separate or merged output.")
        with self._lock:
            config = load_config(self._home)
            environment = self._worker_environment(config, self._key_for(config))
            if self._busy:
                raise SoundNotesError("A transcription is already running.")
            if not self._selection or (not self._batch and not self._selection.is_file()):
                raise SoundNotesError("Import a recording first.")
            queued = [item for item in self._batch if item["status"] in {"pending", "failed"}]
            current = {}
            if self._job:
                current = json.loads((self._job_dir(self._job) / "result.json").read_text(encoding="utf-8"))
            if current.get("merged") or (self._batch and not queued and output != "merge"):
                raise SoundNotesError("This batch is complete. Import files to start another batch.")
            if queued or not self._batch:
                check_backend(config, mode, environment)
            self._busy, self._error = True, ""
            self._closing_requested = False
            source = str(self._selection)
            merge = output == "merge" and bool(self._batch)
            is_batch = bool(self._batch)
            if merge:
                self._active_merge = {"name": self._merge_title([x["source"] for x in self._batch]),
                                      "time": int(time.time())}
        threading.Thread(target=self._run, args=(source, mode, bool(force), environment, queued, merge, is_batch),
                         daemon=True).start()
        return {"ok": True}

    def _transcribe(self, source, mode, force, environment):
        python = str(Path(sys.executable).with_name("python.exe")) if sys.platform == "win32" else sys.executable
        command = [python, "-m", "soundnotes", "--home", str(self._home), "transcribe", source, "--mode", mode]
        if force:
            command.append("--force")
        with (self._home / "gui-process.log").open("a", encoding="utf-8") as log:
            with self._lock:
                if self._closing_requested:
                    return None
                process_started_at = int(time.time())
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log, env=environment,
                          creationflags=HIDDEN | subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
                          start_new_session=sys.platform != "win32")
                self._process = process
            output, _ = process.communicate()
        try:
            try:
                result = json.loads(output.decode("utf-8"))
                if not isinstance(result, dict):
                    raise ValueError()
            except (UnicodeError, ValueError):
                raise SoundNotesError("Transcription process ended without a result. Check the log and retry.") from None
            if process.returncode or not result.get("ok"):
                raise SoundNotesError(result.get("error", "Transcription failed. Check the log and retry."))
        except SoundNotesError:
            # A failed first run has no returned job ID. Recover only this worker's
            # record; matching the source alone could select an older run.
            with self._lock:
                for item in self._records():
                    try:
                        record = json.loads((self._job_dir(item["id"]) / "result.json").read_text(encoding="utf-8"))
                        if (record.get("pid") == process.pid and record.get("source") == source
                                and record.get("started_at", 0) >= process_started_at):
                            self._job = item["id"]
                            break
                    except (OSError, ValueError, TypeError):
                        continue
            raise
        return Path(result["result"]).parent.name, bool(result.get("cached"))

    def _merge_title(self, sources):
        main_name = " ".join(Path(sources[0]).stem.splitlines())
        return (f"{main_name} 等 {len(sources)} 个文件 · 合并转写" if self._language == "zh-CN"
                else f"{main_name} and {len(sources)-1} more · Merged transcript")

    def _merge_batch(self, mode, started_at):
        child_runs = {}
        text_parts, markdown_parts = [], []
        total_chunks = 0
        sources = []
        for item in self._batch:
            directory = self._job_dir(item["job_id"])
            source_record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            transcript = (directory / "transcript.txt").read_text(encoding="utf-8").strip()
            name = " ".join(item["name"].splitlines())
            markdown_name = re.sub(r"[^\w\s-]", lambda match: chr(92) + match[0], name)
            text_parts.append(f"{name}\n\n{transcript}")
            markdown_parts.append(f"## {markdown_name}\n\n{transcript}")
            sources.append(item["source"])
            total_chunks += source_record.get("chunk_count", 0)
            if item.get("merge_run") == _run_key(source_record):
                child_runs[item["job_id"]] = item["merge_run"]

        title = self._merge_title(sources)
        merged_id = f"{token_hex(12)}-{token_hex(6)}"
        destination = self._job_dir(merged_id)
        destination.mkdir()
        text_path, markdown_path = destination / "transcript.txt", destination / "transcript.md"
        atomic_text(text_path, "\n\n".join(text_parts) + "\n")
        atomic_text(markdown_path, "# " + title + "\n\n" + "\n\n".join(markdown_parts) + "\n")
        save_json(destination / "result.json", {
            "child_runs": child_runs,
            "name": title, "source": sources[0], "sources": sources, "merged": True, "status": "complete",
            "mode": mode, "chunk_count": total_chunks, "started_at": started_at, "finished_at": int(time.time()),
            "text": str(text_path), "transcript": str(markdown_path),
        })
        return merged_id

    def _run(self, source, mode, force, environment, queued, merge, is_batch):
        started_at = self._active_merge["time"] if self._active_merge else int(time.time())
        try:
            for item in queued if is_batch else [None]:
                with self._lock:
                    if self._closing_requested:
                        break
                    if item is not None:
                        source = item["source"]
                        self._selection, self._job = Path(source), None
                        item.update(status="running", error="")
                    self._error = ""
                try:
                    result = self._transcribe(source, mode, force and item is None, environment)
                    if result is None:
                        break
                    job_id, cached = result
                    # An older cached input is not a new run owned by this batch.
                    merge_run = None
                    if (merge and not cached) or (not merge and cached):
                        directory = self._job_dir(job_id)
                        run = _run_key(json.loads((directory / "result.json").read_text(encoding="utf-8")))
                        if merge:
                            merge_run = run
                        else:
                            save_json(directory / "standalone.json", run)
                    with self._lock:
                        self._job = job_id
                        if item is not None:
                            item.update(status="complete", job_id=job_id)
                            if merge_run is not None:
                                item["merge_run"] = merge_run
                except Exception as error:
                    with self._lock:
                        self._error = str(error)
                        if item is not None:
                            item.update(status="failed", error=self._error)
                            if self._job is not None:
                                item["job_id"] = self._job
                finally:
                    with self._lock:
                        self._process = None
            with self._lock:
                if merge and not self._closing_requested and all(item["status"] == "complete" for item in self._batch):
                    try:
                        self._job = self._merge_batch(mode, started_at)
                    except (OSError, ValueError, KeyError) as error:
                        self._error = f"Could not merge the transcripts: {error}"
        finally:
            with self._lock:
                self._busy = False
                self._active_merge = None

    def get_settings(self):
        config = load_config(self._home)
        workflow = config["workflow"]
        webhook_configured = False
        try:
            webhook_configured = bool(_read_keychain(self._home, GROK_WEBHOOK_KEYCHAIN))
        except SoundNotesError:
            webhook_configured = False
        return {"agent": workflow.get("agent", "alma"), "asr_prompt": workflow.get("asr_prompt", ""),
                "ai_prompt": workflow.get("ai_prompt", DEFAULT_AI_PROMPT),
                "grok_path": workflow.get("grok_path", ""),
                "grok_webhook_url": workflow.get("grok_webhook_url", ""),
                "grok_webhook_configured": webhook_configured,
                "mode": config["mode"], "ffmpeg": config.get("ffmpeg", "ffmpeg"),
                "local_model": config.get("local", {}).get("model_path", ""),
                "url": config.get("api", {}).get("url", ""),
                "api_ready": bool(self._key_for(config)),
                "keychain_supported": sys.platform == "darwin", "keychain_error": self._keychain_error}

    def set_language(self, language):
        if not isinstance(language, str) or language not in {"en", "zh-CN"}:
            raise SoundNotesError("Unsupported interface language.")
        with self._lock:
            save_json(self._home / "preferences.json", {"language": language})
            self._language = language
        return {"ok": True}

    def choose_setting(self, field):
        import webview
        if field != "ffmpeg":
            raise SoundNotesError("Invalid path setting.")
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for the current transcription to finish.")
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False)
        return str(paths[0]) if paths else None

    def check_environment(self):
        config = load_config(self._home)
        executable(config.get("ffmpeg", "ffmpeg"))
        check_backend(config, config["mode"], self._worker_environment(config, self._key_for(config)))
        return {"ok": True}

    def save_settings(self, values):
        with self._lock:
            if self._busy:
                raise SoundNotesError("Wait for transcription to finish before changing settings.")
            old = load_config(self._home)
            old_api = old.get("api", {})
            key_env = old_api.get("key_env", "DASHSCOPE_API_KEY")
            mode = str(values.get("mode", old.get("mode", "api")))
            if mode not in {"api", "local"}:
                raise SoundNotesError("Choose Qwen API or local MLX transcription.")
            config = {"mode": mode, "ffmpeg": str(values.get("ffmpeg", "")), "chunk_seconds": old.get("chunk_seconds", 60),
                      "audio_codec": old.get("audio_codec", "wav"),
                      "opus_bitrate": old.get("opus_bitrate", 32),
                      "api_workers": old.get("api_workers", 3),
                      "local": {"model_path": str(values.get("local_model", old.get("local", {}).get("model_path", ""))).strip()},
                      "api": {"model": old_api.get("model", "qwen3-asr-flash"),
                              "url": str(values.get("url", "")), "key_env": key_env}}
            previous_workflow = old["workflow"]
            workflow = {name: values.get(name, previous_workflow.get(name, default))
                        for name, default in {"agent": "alma", "asr_prompt": "", "ai_prompt": DEFAULT_AI_PROMPT,
                                              "grok_path": "", "grok_webhook_url": ""}.items()}
            workflow["grok_webhook_url"] = str(workflow.get("grok_webhook_url", "")).strip()
            webhook_key = normalize_webhook_token(str(values.get("grok_webhook_key", "") or ""))
            if not all(isinstance(value, str) and "\x00" not in value for value in workflow.values()):
                raise SoundNotesError("Invalid AI settings.")
            if workflow["agent"] not in AGENTS:
                raise SoundNotesError("Select a supported AI assistant.")
            executable(config["ffmpeg"])
            key = str(values.get("key", "")).strip()
            endpoint = config["api"]["url"]
            active_key = key or self._key_for(config)
            if not active_key and endpoint != self._key_endpoint:
                active_key = _read_keychain(self._home, endpoint)
            environment = self._worker_environment(config, active_key)
            if mode == "local":
                check_backend(config, "local", environment)
            if active_key or endpoint != old_api.get("url"):
                check_backend(config, "api", environment)
            quote = lambda value: json.dumps(value, ensure_ascii=False)
            lines = [f'mode = {quote(mode)}', f'ffmpeg = {quote(config["ffmpeg"])}',
                     f'chunk_seconds = {config["chunk_seconds"]}',
                     f'audio_codec = {quote(config["audio_codec"])}',
                     f'opus_bitrate = {config["opus_bitrate"]}',
                     f'api_workers = {config["api_workers"]}', "", "[api]"]
            lines.extend(f"{name} = {quote(value)}" for name, value in config["api"].items())
            lines.extend(["", "[local]"])
            lines.extend(f"{name} = {quote(value)}" for name, value in config["local"].items())
            lines.extend(["", "[workflow]"])
            lines.extend(f"{name} = {quote(value)}" for name, value in workflow.items())
            lines.append("")
            config_path = self._home / "config.toml"
            previous = config_path.read_text(encoding="utf-8")
            atomic_text(config_path, "\n".join(lines))
            saved_to_keychain = bool(key) and sys.platform == "darwin"
            webhook_key_saved = bool(webhook_key) and sys.platform == "darwin"
            if saved_to_keychain or webhook_key_saved:
                try:
                    if saved_to_keychain:
                        _save_keychain(self._home, endpoint, key)
                    if webhook_key_saved:
                        _save_keychain(self._home, GROK_WEBHOOK_KEYCHAIN, webhook_key)
                except Exception:
                    atomic_text(config_path, previous)
                    raise
            self._key_endpoint, self._api_key = endpoint, active_key
            self._keychain_error = ""
            self._previews.clear()
        webhook_configured = bool(webhook_key)
        if not webhook_configured:
            try:
                webhook_configured = bool(_read_keychain(self._home, GROK_WEBHOOK_KEYCHAIN))
            except SoundNotesError:
                webhook_configured = False
        return {"ok": True, "session_key": bool(key), "keychain_saved": saved_to_keychain,
                "grok_webhook_configured": webhook_configured}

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
        if kind in ("original", "video"):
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
            busy = self._busy
            if self._agent_jobs:
                return False
        if not busy:
            return True
        if not self._window.create_confirmation_dialog("Transcription running", "Closing interrupts this task. Completed chunks will be retained. Close the window?"):
            return False
        with self._lock:
            self._closing_requested = True
            process = self._process
        if not process:
            return True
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
            state = self.select_files(paths)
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
