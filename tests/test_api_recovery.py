"""Regression coverage for interrupted Qwen requests and bounded resume."""
import http.client
import io
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
from threading import Barrier, Event, Lock
import unittest
from unittest.mock import Mock, patch
import urllib.error
import wave

from soundnotes.core import (
    ApiRateLimit,
    ApiTransientError,
    MAX_API_RETRIES,
    SoundNotesError,
    api_chunk,
    run_transcription,
    transcribe_api_chunks,
)


class ApiRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = {
            "mode": "api", "ffmpeg": "ffmpeg", "chunk_seconds": 60,
            "api": {"url": "https://example.com/chat/completions",
                    "model": "qwen3-asr-flash", "key_env": "SOUNDNOTES_TEST_KEY"},
        }
        self.audio = self.root / "chunk-000000.wav"
        with wave.open(str(self.audio), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            stream.writeframes(bytes(32000 * 3))
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}).start()
        self.clock = 0
        patch("soundnotes.core.time.monotonic", side_effect=lambda: self.clock).start()
        patch("soundnotes.core.time.sleep", side_effect=self.advance_clock).start()

    def advance_clock(self, seconds):
        self.clock += seconds

    def test_transient_transport_failures_are_safe_and_request_once(self):
        failures = [
            TimeoutError("private-key"),
            urllib.error.URLError(TimeoutError("private-key")),
            urllib.error.URLError(ConnectionResetError("private-key")),
            http.client.RemoteDisconnected("private-key"),
            http.client.IncompleteRead(b"private-key", 100),
        ]
        for failure in failures:
            with self.subTest(type=type(failure).__name__):
                opener = Mock(side_effect=failure)
                with self.assertRaises(ApiTransientError) as caught:
                    api_chunk(self.audio, self.config, opener)
                self.assertNotIn("private-key", str(caught.exception))
                self.assertEqual(opener.call_count, 1)

    def test_invalid_json_is_retryable_without_exposing_body(self):
        opener = Mock(return_value=io.BytesIO(b"<html>private-key</html>"))
        with self.assertRaises(ApiTransientError) as caught:
            api_chunk(self.audio, self.config, opener)
        self.assertNotIn("private-key", str(caught.exception))
        self.assertEqual(opener.call_count, 1)

    def test_http_errors_classify_retryability_without_exposing_body(self):
        for status in (400, 401, 403, 408, 429, 500, 502, 503, 504):
            with self.subTest(status=status):
                error = urllib.error.HTTPError(
                    self.config["api"]["url"], status, "private-key", {},
                    io.BytesIO(b'{"error":{"message":"private-key"}}'),
                )
                with self.assertRaises(SoundNotesError) as caught:
                    api_chunk(self.audio, self.config, Mock(side_effect=error))
                self.assertEqual(isinstance(caught.exception, ApiTransientError), status >= 500 or status in (408, 429))
                self.assertNotIn("private-key", str(caught.exception))

    def test_certificate_failure_is_not_retried_or_exposed(self):
        for failure in (
            ssl.SSLCertVerificationError("private-key"),
            urllib.error.URLError(ssl.SSLCertVerificationError("private-key")),
        ):
            with self.subTest(type=type(failure).__name__):
                with self.assertRaises(SoundNotesError) as caught:
                    api_chunk(self.audio, self.config, Mock(side_effect=failure))
                self.assertNotIsInstance(caught.exception, ApiTransientError)
                self.assertNotIn("private-key", str(caught.exception))

    def test_request_attempts_are_bounded_and_failure_is_not_cached(self):
        saved = self.root / "chunks"
        saved.mkdir()
        progress = Mock()
        with patch("soundnotes.core.api_chunk", side_effect=ApiTransientError("temporary interruption")) as api:
            with self.assertRaises(SoundNotesError):
                transcribe_api_chunks([self.audio], saved, self.config, progress=progress)
        self.assertEqual(MAX_API_RETRIES, 2)
        self.assertEqual(api.call_count, 1 + MAX_API_RETRIES)
        self.assertFalse((saved / (self.audio.stem + ".txt")).exists())
        retry_updates = [call.args[0] for call in progress.call_args_list if call.args[0] is not None]
        self.assertEqual(len(retry_updates), MAX_API_RETRIES)
        self.assertEqual([event["attempt"] for event in retry_updates], [1, 2])
        for event in retry_updates:
            self.assertEqual(event["max_retries"], MAX_API_RETRIES)
            self.assertTrue({"chunk", "delay", "reason"}.issubset(event))

    def test_cached_and_inflight_successes_survive_retry_exhaustion(self):
        saved = self.root / "chunks"
        saved.mkdir()
        chunks = [self.root / f"chunk-{index:06d}.wav" for index in range(4)]
        (saved / "chunk-000000.txt").write_text("already saved", encoding="utf-8")
        barrier = Barrier(3, timeout=3)
        attempts = {}

        def recognize(path, config):
            attempts[path] = attempts.get(path, 0) + 1
            if attempts[path] == 1:
                barrier.wait()
            if path == chunks[1]:
                raise ApiTransientError("interrupted response")
            return path.stem

        with patch("soundnotes.core.api_chunk", side_effect=recognize):
            with self.assertRaises(SoundNotesError):
                transcribe_api_chunks(chunks, saved, self.config)
        self.assertNotIn(chunks[0], attempts)
        self.assertEqual(attempts[chunks[1]], 1 + MAX_API_RETRIES)
        self.assertEqual(attempts[chunks[2]], 1)
        self.assertEqual(attempts[chunks[3]], 1)
        self.assertEqual((saved / "chunk-000000.txt").read_text(), "already saved")
        self.assertFalse((saved / "chunk-000001.txt").exists())
        for index in (2, 3):
            self.assertEqual((saved / f"chunk-{index:06d}.txt").read_text(), chunks[index].stem)

    def test_transient_failure_recovers_without_resending_successful_chunk(self):
        saved = self.root / "chunks"
        saved.mkdir()
        second = self.root / "chunk-000001.wav"
        attempts = {}

        def recognize(path, config):
            attempts[path] = attempts.get(path, 0) + 1
            if path == self.audio and attempts[path] == 1:
                raise ApiTransientError("temporary interruption")
            return path.stem

        with patch("soundnotes.core.api_chunk", side_effect=recognize):
            transcribe_api_chunks([self.audio, second], saved, self.config)
        self.assertEqual(attempts, {self.audio: 2, second: 1})
        self.assertEqual((saved / (self.audio.stem + ".txt")).read_text(), self.audio.stem)

    def test_new_requests_drop_to_one_worker_after_transient_failure(self):
        saved = self.root / "chunks"
        saved.mkdir()
        chunks = [self.root / f"chunk-{index:06d}.wav" for index in range(6)]
        initial_wave = Barrier(3, timeout=3)
        failure_observed = Event()
        guard = Lock()
        attempts = {}
        active_new = 0
        peak_new = 0

        def recognize(path, config):
            nonlocal active_new, peak_new
            attempts[path] = attempts.get(path, 0) + 1
            if path in chunks[:3] and attempts[path] == 1:
                initial_wave.wait()
                if path == chunks[0]:
                    raise ApiTransientError("temporary interruption")
                self.assertTrue(failure_observed.wait(3))
                return path.stem
            with guard:
                active_new += 1
                peak_new = max(peak_new, active_new)
            # A real bounded wait lets incorrectly concurrent submissions overlap.
            Event().wait(0.02)
            with guard:
                active_new -= 1
            return path.stem

        def progress(value):
            if value is not None:
                failure_observed.set()

        with patch("soundnotes.core.api_chunk", side_effect=recognize):
            transcribe_api_chunks(chunks, saved, self.config, progress=progress)
        self.assertEqual(peak_new, 1)
        self.assertEqual(attempts[chunks[0]], 2)
        self.assertEqual([attempts[chunk] for chunk in chunks[1:]], [1] * 5)
        self.assertEqual(len(list(saved.glob("*.txt"))), 6)

    def test_long_retry_after_and_permanent_errors_do_not_repeat_requests(self):
        saved = self.root / "chunks"
        saved.mkdir()
        for error in (ApiRateLimit("31"), SoundNotesError("HTTP 401")):
            with self.subTest(error=type(error).__name__):
                with patch("soundnotes.core.api_chunk", side_effect=error) as api:
                    with self.assertRaises(SoundNotesError):
                        transcribe_api_chunks([self.audio], saved, self.config)
                self.assertEqual(api.call_count, 1)
                self.assertFalse((saved / (self.audio.stem + ".txt")).exists())

    def test_failure_persists_error_and_resume_only_submits_missing_chunk(self):
        source = self.root / "recording.m4a"
        source.write_bytes(b"recording fixture")

        def prepare(command, **kwargs):
            for index in range(2):
                Path(command[-1].replace("%06d", f"{index:06d}")).write_bytes(b"wav fixture")
            return subprocess.CompletedProcess(command, 0)

        def recognize(path, config):
            if path.name == "chunk-000001.wav":
                raise SoundNotesError("synthetic safe failure")
            return "first saved segment"

        with patch("soundnotes.core.executable", return_value="ffmpeg"), patch("soundnotes.core.subprocess.run", side_effect=prepare):
            with patch("soundnotes.core.api_chunk", side_effect=recognize):
                with self.assertRaises(SoundNotesError):
                    run_transcription(source, self.root, self.config)
            manifest = next((self.root / "jobs").glob("*/result.json"))
            state = json.loads(manifest.read_text())
            self.assertEqual(state["status"], "incomplete")
            self.assertEqual(state["error"], "synthetic safe failure")
            self.assertFalse((manifest.parent / "transcript.txt").exists())
            self.assertFalse((manifest.parent / ".lock").exists())
            with patch("soundnotes.core.api_chunk", return_value="resumed segment") as api:
                result = run_transcription(source, self.root, self.config)
            self.assertEqual([call.args[0].name for call in api.call_args_list], ["chunk-000001.wav"])
            self.assertEqual(Path(result["text"]).read_text(), "first saved segment\n\nresumed segment\n")
            recovered = json.loads(manifest.read_text())
            self.assertEqual(recovered["status"], "complete")
            self.assertFalse(recovered.get("error"))
            self.assertFalse(recovered.get("retry"))


if __name__ == "__main__":
    unittest.main()
