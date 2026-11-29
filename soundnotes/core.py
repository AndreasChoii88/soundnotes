"""Media processing and ASR; no summary model and no publishing side effects."""
import base64
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from email.utils import parsedate_to_datetime
import hashlib
import io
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
import wave


class SoundNotesError(Exception):
    pass


API_WORKERS = 3
MAX_RATE_LIMIT_WAIT = 30
MIN_ASR_AUDIO_SECONDS = 2


class ApiRateLimit(SoundNotesError):
    def __init__(self, retry_after):
        super().__init__("ASR API returned HTTP 429 (rate limit). Completed chunks are retained.")
        self.delay = 2.0
        if retry_after:
            try:
                if retry_after.isdecimal():
                    self.delay = int(retry_after)
                else:
                    self.delay = max(0, parsedate_to_datetime(retry_after).timestamp() - time.time())
            except (ValueError, OverflowError, OSError):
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
    workflow = config.setdefault("workflow", {})
    if "asr_prompt" not in workflow:
        installed_skill = Path.home() / ".codex/skills/soundnotes-class-notes/SKILL.md"
        bundled_skill = Path(__file__).with_name("ui") / "transcription-skill.md"
        skill = installed_skill if installed_skill.is_file() else bundled_skill
        workflow["asr_prompt"] = skill.read_text(encoding="utf-8") if skill.is_file() else ""
    config["mode"] = "api"  # Older settings may still select the removed local backend.
    return config


def executable(value):
    found = shutil.which(value)
    if found:
        return found
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return str(candidate.absolute())
    raise SoundNotesError(f"Executable not found: {value}")


def check_backend(config, mode, environment=None):
    if mode != "api":
        raise SoundNotesError("Only Qwen API transcription is supported.")
    api = config.get("api", {})
    url = urllib.parse.urlsplit(api.get("url", ""))
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise SoundNotesError("API URL must be HTTPS without embedded credentials.")
    environment = os.environ if environment is None else environment
    if not environment.get(api.get("key_env", "DASHSCOPE_API_KEY")):
        raise SoundNotesError("API key environment variable is missing; no paid request was sent.")


def api_chunk(path, config, opener=None):
    api = config["api"]
    key = os.environ.get(api.get("key_env", "DASHSCOPE_API_KEY"))
    if not key:
        raise SoundNotesError("API key environment variable is missing.")
    # FFmpeg may leave an extremely short final WAV at a segment boundary.
    # Pad only the request payload so the recording and cached segments stay intact.
    audio = path.read_bytes()
    with wave.open(io.BytesIO(audio), "rb") as source:
        frames = source.getnframes()
        minimum = source.getframerate() * MIN_ASR_AUDIO_SECONDS
        if frames < minimum:
            # The FFmpeg command produces signed 16-bit PCM, whose silence is zero.
            silence = bytes((minimum - frames) * source.getnchannels() * source.getsampwidth())
            padded = io.BytesIO()
            with wave.open(padded, "wb") as output:
                output.setparams(source.getparams())
                output.writeframes(source.readframes(frames) + silence)
            audio = padded.getvalue()
    encoded = base64.b64encode(audio).decode("ascii")
    body = {
        "model": api.get("model", "qwen3-asr-flash"),
        "messages": [{"role": "user", "content": [{
            "type": "input_audio", "input_audio": {"data": "data:audio/wav;base64," + encoded}
        }]}],
        "stream": False,
        "asr_options": {"language": "zh", "enable_itn": True},
    }
    prompt = config.get("workflow", {}).get("asr_prompt", "")
    if prompt.strip():
        body["messages"].insert(0, {"role": "system", "content": [{"type": "text", "text": prompt}]})
    request = urllib.request.Request(api["url"], json.dumps(body).encode("utf-8"),
                                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    # Do not automatically retry a possibly billed request after an ambiguous timeout.
    try:
        with (opener or urllib.request.build_opener(NoRedirect).open)(request, timeout=180) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise ApiRateLimit(error.headers.get("Retry-After") if error.headers else None) from None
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


def transcribe_api_chunks(chunks, text_dir, config):
    pending = deque(chunk for chunk in chunks if not (text_dir / (chunk.stem + ".txt")).is_file())
    done = len(chunks) - len(pending)
    in_flight = {}
    retried = set()
    limit = API_WORKERS
    resume_at = 0
    failure = None

    with ThreadPoolExecutor(max_workers=API_WORKERS) as executor:
        while in_flight or (pending and failure is None):
            if failure is None:
                # On explicit throttling, drain the outstanding requests before retrying at one worker.
                delay = resume_at - time.monotonic()
                if delay > 0 and not in_flight:
                    time.sleep(delay)
                    delay = 0
                if delay <= 0:
                    while pending and len(in_flight) < limit:
                        chunk = pending.popleft()
                        in_flight[executor.submit(api_chunk, chunk, config)] = chunk

            completed, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in completed:
                chunk = in_flight.pop(future)
                try:
                    atomic_text(text_dir / (chunk.stem + ".txt"), future.result())
                    done += 1
                    print(f"Transcribed {done}/{len(chunks)}", file=sys.stderr, flush=True)
                except ApiRateLimit as error:
                    if chunk in retried or error.delay > MAX_RATE_LIMIT_WAIT:
                        failure = failure or error
                    else:
                        retried.add(chunk)
                        pending.appendleft(chunk)
                        limit = 1
                        resume_at = max(resume_at, time.monotonic() + max(1, error.delay))
                except (SoundNotesError, OSError) as error:
                    # Keep successful in-flight results, and stop submitting after an ambiguous failure.
                    failure = failure or error

    if isinstance(failure, OSError):
        raise SoundNotesError("Could not save an ASR segment. Completed chunks are retained.") from failure
    if failure is not None:
        raise failure


def source_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_transcription(source, home, config, mode=None, keep_audio=False, force=False):
    source = Path(source).expanduser().resolve()
    if not source.is_file() or source.stat().st_size == 0:
        raise SoundNotesError("Input must be a non-empty local video or audio file.")
    mode = mode or "api"
    if mode != "api":
        raise SoundNotesError("Only Qwen API transcription is supported.")
    ffmpeg = executable(config.get("ffmpeg", "ffmpeg"))
    chunk_seconds = config.get("chunk_seconds", 60)
    if isinstance(chunk_seconds, bool) or not isinstance(chunk_seconds, int) or not 10 <= chunk_seconds <= 60:
        raise SoundNotesError("chunk_seconds must be an integer between 10 and 60.")
    digest = source_hash(source)
    settings = {"mode": mode, "chunk_seconds": chunk_seconds, "backend": config.get(mode, {})}
    asr_prompt = config.get("workflow", {}).get("asr_prompt", "")
    if asr_prompt.strip():
        settings["asr_prompt"] = asr_prompt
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
            transcribe_api_chunks(chunks, text_dir, config)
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

