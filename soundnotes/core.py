"""Media processing and ASR; no summary model and no publishing side effects."""
import base64
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from email.utils import parsedate_to_datetime
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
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
MAX_API_RETRIES = 2
MIN_ASR_AUDIO_SECONDS = 2


class ApiTransientError(SoundNotesError):
    """A bounded retry may recover this request; never includes raw response data."""

    def __init__(self, message, delay=2):
        super().__init__(message)
        self.delay = delay


class ApiRateLimit(ApiTransientError):
    def __init__(self, retry_after):
        super().__init__("千问接口限流（HTTP 429）。请稍后继续转写。")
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


def api_connection_error(error):
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, ssl.SSLCertVerificationError):
        return SoundNotesError("无法验证千问接口的 HTTPS 证书。请检查系统时间、证书或代理设置后继续转写。")
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return ApiTransientError("等待千问接口响应超时。")
    if isinstance(reason, socket.gaierror):
        return ApiTransientError("无法解析千问接口域名。请检查网络或代理设置。")
    if isinstance(reason, http.client.HTTPException):
        return ApiTransientError("千问接口的响应在传输途中中断。")
    return ApiTransientError("与千问接口的连接中断或暂时无法建立。请检查网络或代理设置。")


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
    if config.get("mode") not in {"api", "local"}:
        config["mode"] = "api"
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
    if mode == "local":
        if sys.platform != "darwin":
            raise SoundNotesError("The experimental local MLX mode requires an Apple Silicon Mac.")
        model = Path(config.get("local", {}).get("model_path", "")).expanduser()
        if not model.is_dir() or not (model / "config.json").is_file() or not list(model.glob("*.safetensors")):
            raise SoundNotesError("Choose a complete local Qwen3-ASR model folder in Settings.")
        try:
            import mlx_qwen3_asr  # noqa: F401
        except ImportError:
            raise SoundNotesError("Local MLX runtime is missing; install the local Mac dependency.") from None
        return
    if mode != "api":
        raise SoundNotesError("Choose Qwen API or local MLX transcription.")
    api = config.get("api", {})
    url = urllib.parse.urlsplit(api.get("url", ""))
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise SoundNotesError("API URL must be HTTPS without embedded credentials.")
    environment = os.environ if environment is None else environment
    if not environment.get(api.get("key_env", "DASHSCOPE_API_KEY")):
        raise SoundNotesError("API key environment variable is missing; no paid request was sent.")


def audio_options(config):
    codec = config.get("audio_codec", "wav")
    if codec not in ("wav", "opus"):
        raise SoundNotesError("audio_codec must be wav or opus.")
    bitrate = config.get("opus_bitrate", 32)
    if isinstance(bitrate, bool) or not isinstance(bitrate, int) or not 16 <= bitrate <= 128:
        raise SoundNotesError("opus_bitrate must be an integer between 16 and 128 kbps.")
    workers = config.get("api_workers", API_WORKERS)
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 12:
        raise SoundNotesError("api_workers must be an integer between 1 and 12.")
    return codec, bitrate, workers


def api_chunk(path, config, opener=None):
    api = config["api"]
    key = os.environ.get(api.get("key_env", "DASHSCOPE_API_KEY"))
    if not key:
        raise SoundNotesError("API key environment variable is missing.")
    # FFmpeg may leave an extremely short final WAV at a segment boundary.
    # Pad only the request payload so the recording and cached segments stay intact.
    audio = path.read_bytes()
    if path.suffix == ".wav":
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
        mime = "audio/wav"
    elif path.suffix == ".ogg":
        mime = "audio/ogg"
    else:
        raise SoundNotesError("Unsupported temporary audio format.")
    encoded = base64.b64encode(audio).decode("ascii")
    body = {
        "model": api.get("model", "qwen3-asr-flash"),
        "messages": [{"role": "user", "content": [{
            "type": "input_audio", "input_audio": {"data": "data:" + mime + ";base64," + encoded}
        }]}],
        "stream": False,
        "asr_options": {"language": "zh", "enable_itn": True},
    }
    prompt = config.get("workflow", {}).get("asr_prompt", "")
    if prompt.strip():
        body["messages"].insert(0, {"role": "system", "content": [{"type": "text", "text": prompt}]})
    request = urllib.request.Request(api["url"], json.dumps(body).encode("utf-8"),
                                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    # One attempt only. The scheduler owns the shared retry budget and cooldown.
    try:
        with (opener or urllib.request.build_opener(NoRedirect).open)(request, timeout=180) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        code = error.code
        retry_after = error.headers.get("Retry-After") if error.headers else None
        error.close()
        if code == 429:
            raise ApiRateLimit(retry_after) from None
        if code in {408, 500, 502, 503, 504}:
            raise ApiTransientError(f"千问接口暂时无法完成请求（HTTP {code}）。",
                                    delay=ApiRateLimit(retry_after).delay) from None
        detail = {
            400: "请求参数或音频不被接口接受，请检查模型和接口地址。",
            401: "API 密钥无效或已过期，请在设置中更新密钥。",
            402: "账户额度不足，请检查百炼账户余额和计费状态。",
            403: "访问被拒绝，请检查模型权限、账户额度和服务开通状态。",
            404: "接口或模型不存在，请检查设置中的接口地址和模型。",
            413: "音频请求过大，请缩短转写分段。",
        }.get(code, "接口拒绝了请求，请检查接口配置或服务状态。")
        raise SoundNotesError(f"千问接口返回 HTTP {code}：{detail}") from None
    except (OSError, http.client.HTTPException) as error:
        raise api_connection_error(error) from None
    except (ValueError, UnicodeError):
        raise ApiTransientError("千问接口未返回有效的 JSON 数据，响应可能为空、损坏或被代理替换。") from None
    try:
        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise SoundNotesError("ASR response was truncated; the chunk was not marked complete.")
        text = choice["message"]["content"]
        if not isinstance(text, str):
            raise TypeError()
        return text.strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        raise SoundNotesError("千问接口返回的数据格式不符合语音转写要求，请检查接口地址和模型。") from None


def transcribe_api_chunks(chunks, text_dir, config, progress=None):
    _, _, workers = audio_options(config)
    pending = deque(chunk for chunk in chunks if not (text_dir / (chunk.stem + ".txt")).is_file())
    done = len(chunks) - len(pending)
    in_flight = {}
    retries = {}
    limit = workers
    resume_at = 0
    failure = None
    retry_state = None

    def report_retry(value):
        if progress:
            progress(value)

    print(f"Transcribed {done}/{len(chunks)} (saved segments reused)", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        while in_flight or (pending and failure is None):
            if failure is None:
                # On explicit throttling, drain the outstanding requests before retrying at one worker.
                delay = resume_at - time.monotonic()
                if delay > 0 and not in_flight:
                    time.sleep(delay)
                    delay = 0
                if delay <= 0:
                    if retry_state:
                        report_retry(None)
                        retry_state = None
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
                except ApiTransientError as error:
                    attempts = retries.get(chunk, 0)
                    if failure is not None:
                        continue  # Drain/save successes without scheduling further paid requests.
                    if attempts >= MAX_API_RETRIES or error.delay > MAX_RATE_LIMIT_WAIT:
                        failure = SoundNotesError(
                            f"{error} 第 {chunks.index(chunk) + 1}/{len(chunks)} 段未完成。"
                            + (f"已自动重试 {attempts} 次。" if attempts else "接口要求等待较长时间，已暂停。")
                            + "已完成分段已保存，稍后点击“继续转写”只补未完成分段。")
                    else:
                        attempts += 1
                        retries[chunk] = attempts
                        pending.appendleft(chunk)
                        limit = 1
                        delay = max(1, error.delay) * (2 ** (attempts - 1))
                        delay = min(delay, MAX_RATE_LIMIT_WAIT)
                        resume_at = max(resume_at, time.monotonic() + delay)
                        retry_state = {"chunk": chunk.stem, "attempt": attempts,
                                       "max_retries": MAX_API_RETRIES, "delay": delay, "reason": str(error)}
                        report_retry(retry_state)
                        print(f"ASR retry {attempts}/{MAX_API_RETRIES} {chunk.stem} in {delay:g}s: {error}"
                              " Only unfinished segments are retried; the provider may bill repeated requests.",
                              file=sys.stderr, flush=True)
                except (SoundNotesError, OSError) as error:
                    # Permanent configuration and local-save errors must not be retried.
                    failure = failure or error

    report_retry(None)
    if isinstance(failure, OSError):
        raise SoundNotesError("Could not save an ASR segment. Completed chunks are retained.") from failure
    if failure is not None:
        raise failure


def transcribe_local_chunks(chunks, text_dir, config):
    """Load MLX once, then checkpoint each segment in source order."""
    from mlx_qwen3_asr import Session

    pending = [chunk for chunk in chunks if not (text_dir / (chunk.stem + ".txt")).is_file()]
    print(f"Transcribed {len(chunks) - len(pending)}/{len(chunks)} (saved segments reused)", file=sys.stderr, flush=True)
    if not pending:
        return
    session = Session(model=str(Path(config["local"]["model_path"]).expanduser().resolve()))
    prompt = config.get("workflow", {}).get("asr_prompt", "")
    for chunk in pending:
        # Apple recommends deferring sustained work when thermal pressure is serious.
        try:
            from Foundation import NSProcessInfo
            while NSProcessInfo.processInfo().thermalState() >= 2:
                print("Mac thermal pressure is high; local transcription is cooling down.", file=sys.stderr, flush=True)
                time.sleep(10)
        except ImportError:
            pass
        try:
            result = session.transcribe(str(chunk), language="Chinese", context=prompt)
            recognized = result.text.strip()
            if not recognized:
                raise SoundNotesError(f"Local ASR returned no text for {chunk.name}; completed segments were kept.")
            atomic_text(text_dir / (chunk.stem + ".txt"), recognized)
            print(f"Transcribed {len(chunks) - len(pending) + pending.index(chunk) + 1}/{len(chunks)}", file=sys.stderr, flush=True)
        except SoundNotesError:
            raise
        except Exception as error:
            raise SoundNotesError(f"Local ASR could not finish {chunk.name}: {type(error).__name__}. Completed segments were kept.") from error


def source_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_transcription(source, home, config, mode=None, keep_audio=False, force=False):
    source = Path(source).expanduser().resolve()
    if not source.is_file() or source.stat().st_size == 0:
        raise SoundNotesError("Input must be a non-empty local video or audio file.")
    mode = mode or config.get("mode", "api")
    if mode not in {"api", "local"}:
        raise SoundNotesError("Choose Qwen API or local MLX transcription.")
    ffmpeg = executable(config.get("ffmpeg", "ffmpeg"))
    chunk_seconds = config.get("chunk_seconds", 60)
    if isinstance(chunk_seconds, bool) or not isinstance(chunk_seconds, int) or not 10 <= chunk_seconds <= 60:
        raise SoundNotesError("chunk_seconds must be an integer between 10 and 60.")
    codec, bitrate, _ = audio_options(config)
    if mode == "local":
        codec = "wav"
    digest = source_hash(source)
    settings = {"mode": mode, "chunk_seconds": chunk_seconds, "backend": config.get(mode, {})}
    if codec == "opus":
        settings["audio"] = {"codec": codec, "bitrate": bitrate}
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
        # Re-extraction must not mix a previous partial run's old WAV/Opus tails.
        for old_audio in (*audio_dir.glob("chunk-*.wav"), *audio_dir.glob("chunk-*.ogg")):
            old_audio.unlink()
        save_json(manifest_path, state)
        print("Extracting audio…", file=sys.stderr, flush=True)
        with log_path.open("a", encoding="utf-8") as log:
            extension = "ogg" if codec == "opus" else "wav"
            encoding = (["-c:a", "libopus", "-b:a", f"{bitrate}k", "-compression_level", "1"]
                        if codec == "opus" else ["-c:a", "pcm_s16le"])
            result = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                                     "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
                                     *encoding, "-f", "segment", "-segment_time", str(chunk_seconds),
                                     "-reset_timestamps", "1", str(audio_dir / f"chunk-%06d.{extension}")],
                                    stdout=log, stderr=log, shell=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            if result.returncode:
                raise SoundNotesError(f"FFmpeg failed; inspect {log_path}")
            chunks = sorted(audio_dir.glob(f"chunk-*.{extension}"))
            if not chunks:
                raise SoundNotesError("No audio chunks were produced.")
            if codec == "opus":
                # Decode only the last chunk to detect a sub-2-second tail. WAV
                # request padding is already supported; keep every other chunk Opus.
                tail = chunks[-1].with_suffix(".wav")
                probe = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                                        "-i", str(chunks[-1]), "-ac", "1", "-ar", "16000",
                                        "-c:a", "pcm_s16le", str(tail)],
                                       stdout=log, stderr=log, shell=False,
                                       creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
                if probe.returncode:
                    raise SoundNotesError(f"FFmpeg could not inspect final audio chunk; inspect {log_path}")
                with wave.open(str(tail), "rb") as last_audio:
                    short_tail = last_audio.getnframes() < last_audio.getframerate() * MIN_ASR_AUDIO_SECONDS
                if short_tail:
                    chunks[-1].unlink()
                    chunks[-1] = tail
                else:
                    tail.unlink()
            state.update(status="transcribing", chunk_count=len(chunks))
            save_json(manifest_path, state)
            def update_retry(retry):
                state["retry"] = retry
                save_json(manifest_path, state)
                if retry:
                    log.write(f"ASR retry {retry['attempt']}/{retry['max_retries']} "
                              f"{retry['chunk']}: {retry['reason']}\n")
                    log.flush()

            if mode == "local":
                transcribe_local_chunks(chunks, text_dir, config)
            else:
                transcribe_api_chunks(chunks, text_dir, config, progress=update_retry)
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
    except BaseException as error:
        state["status"] = "incomplete"
        state["retry"] = None
        state["error"] = (str(error) if isinstance(error, SoundNotesError)
                          else "转写已中断，已完成分段已保存。请检查网络和本地存储后继续转写。")
        save_json(manifest_path, state)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(state["error"] + "\n")
        raise
    finally:
        lock.unlink(missing_ok=True)

