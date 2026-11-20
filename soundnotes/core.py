"""Media processing and ASR; no summary model and no publishing side effects."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request


class SoundNotesError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


def atomic_text(path, text):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def save_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_config(home):
    path = home / "config.toml"
    if not path.is_file():
        raise SoundNotesError("Run soundnotes init first, then edit config.toml.")
    with path.open("rb") as stream:
        config = tomllib.load(stream)
    if config.get("mode") not in {"local", "api"}:
        raise SoundNotesError("Configuration mode must be local or api.")
    return config


def executable(value):
    found = shutil.which(value)
    if found:
        return found
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return str(candidate.absolute())
    raise SoundNotesError(f"Executable not found: {value}")


def check_backend(config, mode):
    if mode == "local":
        local = config.get("local", {})
        executable(local.get("python", sys.executable))
        engine = local.get("engine", "torch")
        if engine not in {"torch", "mlx"}:
            raise SoundNotesError("Local engine must be torch or mlx.")
        if engine == "mlx" and (sys.platform != "darwin" or os.uname().machine != "arm64"):
            raise SoundNotesError("MLX requires an Apple Silicon Mac; use torch CPU or API here.")
        if not Path(local.get("model_path", "")).expanduser().is_dir() or not local.get("model_path"):
            raise SoundNotesError("Configure an existing, downloaded local model_path.")
    else:
        api = config.get("api", {})
        url = urllib.parse.urlsplit(api.get("url", ""))
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise SoundNotesError("API URL must be HTTPS without embedded credentials.")
        if not os.environ.get(api.get("key_env", "DASHSCOPE_API_KEY")):
            raise SoundNotesError("API key environment variable is missing; no paid request was sent.")


def api_chunk(path, config, opener=None):
    api = config["api"]
    key = os.environ.get(api.get("key_env", "DASHSCOPE_API_KEY"))
    if not key:
        raise SoundNotesError("API key environment variable is missing.")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    body = {
        "model": api.get("model", "qwen3-asr-flash"),
        "messages": [{"role": "user", "content": [{
            "type": "input_audio", "input_audio": {"data": "data:audio/wav;base64," + encoded}
        }]}],
        "stream": False,
        "asr_options": {"language": "zh", "enable_itn": True},
    }
    request = urllib.request.Request(api["url"], json.dumps(body).encode("utf-8"),
                                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    # Do not automatically retry a possibly billed request after an ambiguous timeout.
    try:
        with (opener or urllib.request.build_opener(NoRedirect).open)(request, timeout=180) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise SoundNotesError(f"ASR API returned HTTP {error.code}; response body omitted.") from None
    except (OSError, ValueError) as error:
        raise SoundNotesError("ASR API request failed or returned invalid JSON; retry may incur another charge.") from None
    try:
        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise SoundNotesError("ASR response was truncated; the chunk was not marked complete.")
        text = choice["message"]["content"]
        if not isinstance(text, str):
            raise TypeError()
        return text.strip()
    except (KeyError, IndexError, TypeError):
        raise SoundNotesError("ASR API returned an unexpected response structure.") from None


def source_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_transcription(source, home, config, mode=None, keep_audio=False, force=False):
    source = Path(source).expanduser().resolve()
    if not source.is_file() or source.stat().st_size == 0:
        raise SoundNotesError("Input must be a non-empty local video or audio file.")
    mode = mode or config["mode"]
    if mode not in {"api", "local"}:
        raise SoundNotesError("Unknown mode.")
    ffmpeg = executable(config.get("ffmpeg", "ffmpeg"))
    chunk_seconds = config.get("chunk_seconds", 60)
    if isinstance(chunk_seconds, bool) or not isinstance(chunk_seconds, int) or not 10 <= chunk_seconds <= 60:
        raise SoundNotesError("chunk_seconds must be an integer between 10 and 60.")
    digest = source_hash(source)
    settings = {"mode": mode, "chunk_seconds": chunk_seconds, "backend": config.get(mode, {})}
    settings_hash = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:12]
    job = home / "jobs" / (digest[:24] + "-" + settings_hash)
    job.mkdir(parents=True, exist_ok=True)
    manifest_path = job / "result.json"
    if manifest_path.is_file():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not force and previous.get("status") == "complete" and (job / "transcript.txt").is_file() and (job / "transcript.md").is_file():
            return {"ok": True, "cached": True, "result": str(manifest_path),
                    "transcript": str(job / "transcript.md"), "text": str(job / "transcript.txt")}
    check_backend(config, mode)
    lock = job / ".lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise SoundNotesError(f"Job is locked: {job}. Check for an active process before removing a stale .lock.") from None
    os.close(descriptor)
    audio_dir = job / "audio"
    text_dir = job / "chunks"
    audio_dir.mkdir(exist_ok=True)
    text_dir.mkdir(exist_ok=True)
    state = {"status": "extracting", "source": str(source), "source_sha256": digest,
             "mode": mode, "chunk_seconds": chunk_seconds, "started_at": int(time.time()), "pid": os.getpid()}
    log_path = job / "process.log"
    try:
        if force:
            for old_chunk in text_dir.glob("chunk-*.txt"):
                old_chunk.unlink()
        save_json(manifest_path, state)
        print("Extracting audio…", file=sys.stderr, flush=True)
        with log_path.open("a", encoding="utf-8") as log:
            result = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                                     "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
                                     "-c:a", "pcm_s16le", "-f", "segment", "-segment_time", str(chunk_seconds),
                                     "-reset_timestamps", "1", str(audio_dir / "chunk-%06d.wav")],
                                    stdout=log, stderr=log, shell=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            if result.returncode:
                raise SoundNotesError(f"FFmpeg failed; inspect {log_path}")
            chunks = sorted(audio_dir.glob("chunk-*.wav"))
            if not chunks:
                raise SoundNotesError("No audio chunks were produced.")
            state.update(status="transcribing", chunk_count=len(chunks))
            save_json(manifest_path, state)
            if mode == "local":
                local = config["local"]
                worker_config = {"engine": local.get("engine", "torch"),
                                 "model_path": str(Path(local["model_path"]).expanduser().absolute()),
                                 "audio_dir": str(audio_dir), "text_dir": str(text_dir),
                                 "cache_dir": str(home / "cache")}
                request_file = job / "worker.json"
                save_json(request_file, worker_config)
                environment = os.environ.copy()
                environment["PYTHONUTF8"] = "1"
                print("Transcribing with local model…", file=sys.stderr, flush=True)
                result = subprocess.run([executable(local.get("python", sys.executable)),
                                         str(Path(__file__).with_name("worker.py")), str(request_file)],
                                        stdout=log, stderr=log, env=environment, shell=False,
                                        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
                if result.returncode:
                    raise SoundNotesError(f"Local ASR failed; completed chunks are retained. Inspect {log_path}")
            else:
                for index, chunk in enumerate(chunks, 1):
                    target = text_dir / (chunk.stem + ".txt")
                    if not target.exists():
                        atomic_text(target, api_chunk(chunk, config))
                    print(f"Transcribed {index}/{len(chunks)}", file=sys.stderr, flush=True)
        transcripts = []
        for chunk in chunks:
            target = text_dir / (chunk.stem + ".txt")
            if not target.is_file():
                raise SoundNotesError("Missing chunk result; rerun to resume.")
            transcripts.append(target.read_text(encoding="utf-8").strip())
        text = "\n\n".join(part for part in transcripts if part)
        if not text:
            raise SoundNotesError("No speech recognized. No transcript was marked complete.")
        atomic_text(job / "transcript.txt", text + "\n")
        atomic_text(job / "transcript.md", "# 课堂转写原文\n\n" + text + "\n")
        state.update(status="complete", characters=len(text), transcript=str(job / "transcript.md"),
                     text=str(job / "transcript.txt"), finished_at=int(time.time()))
        save_json(manifest_path, state)
        if not keep_audio:
            for chunk in chunks:
                try:
                    chunk.unlink()
                except OSError:
                    pass  # A locked temporary audio file must not invalidate a successful transcript.
        return {"ok": True, "cached": False, "result": str(manifest_path),
                "transcript": str(job / "transcript.md"), "text": str(job / "transcript.txt"),
                "chunks": len(chunks), "characters": len(text)}
    except BaseException:
        state["status"] = "incomplete"
        save_json(manifest_path, state)
        raise
    finally:
        lock.unlink(missing_ok=True)

