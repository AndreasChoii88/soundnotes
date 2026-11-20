import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error

from soundnotes.cli import init_config, main
from soundnotes.core import SoundNotesError, api_chunk, check_backend, run_transcription, save_json
from soundnotes.worker import main as worker_main


class SoundNotesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "课堂 video; name.mp4"
        self.source.write_bytes(b"video fixture")
        self.config = {"mode": "api", "ffmpeg": "ffmpeg", "chunk_seconds": 60,
                       "api": {"model": "qwen3-asr-flash", "url": "https://example.com/chat/completions", "key_env": "SOUNDNOTES_TEST_KEY"}}

    def test_init_preserves_existing_config(self):
        init_config(self.root)
        original = (self.root / "config.toml").read_bytes()
        with self.assertRaises(SoundNotesError):
            init_config(self.root)
        self.assertEqual(original, (self.root / "config.toml").read_bytes())

    def test_invalid_input_creates_no_jobs(self):
        with self.assertRaises(SoundNotesError):
            run_transcription(self.root / "missing.mp4", self.root, self.config)
        self.assertFalse((self.root / "jobs").exists())

    def test_missing_key_and_insecure_endpoint_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SoundNotesError):
                check_backend(self.config, "api")
        self.config["api"]["url"] = "http://example.com/api"
        with self.assertRaises(SoundNotesError):
            check_backend(self.config, "api")

    def test_api_encodes_audio_and_does_not_expose_key(self):
        audio = self.root / "chunk.wav"
        audio.write_bytes(b"audio bytes")
        def opener(request, timeout):
            payload = json.loads(request.data)
            self.assertEqual(timeout, 180)
            self.assertEqual(request.get_header("Authorization"), "Bearer private-key")
            self.assertTrue(payload["messages"][0]["content"][0]["input_audio"]["data"].startswith("data:audio/wav;base64,"))
            return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "课堂文字"}}]}).encode())
        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}):
            self.assertEqual(api_chunk(audio, self.config, opener), "课堂文字")
            def failing(request, timeout):
                raise urllib.error.HTTPError(request.full_url, 401, "private-key", {}, io.BytesIO(b"private-key"))
            with self.assertRaises(SoundNotesError) as caught:
                api_chunk(audio, self.config, failing)
            self.assertNotIn("private-key", str(caught.exception))

    def test_truncated_api_response_not_accepted(self):
        audio = self.root / "chunk.wav"
        audio.write_bytes(b"audio")
        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "key"}):
            with self.assertRaises(SoundNotesError):
                api_chunk(audio, self.config, lambda *a, **k: io.BytesIO(b'{"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}'))

    def fake_ffmpeg(self, command, **kwargs):
        self.assertFalse(kwargs["shell"])
        self.assertIn(str(self.source.resolve()), command)
        pattern = command[-1]
        for index in range(2):
            Path(pattern.replace("%06d", f"{index:06d}")).write_bytes(b"wav")
        return subprocess.CompletedProcess(command, 0)

    def test_resume_cache_cleanup_and_no_transcript_stdout(self):
        calls = []
        def recognize(path, config):
            calls.append(path.name)
            if len(calls) == 2:
                raise SoundNotesError("temporary API failure")
            return "中文课程知识"
        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}), patch("soundnotes.core.executable", return_value="ffmpeg"), patch("soundnotes.core.subprocess.run", side_effect=self.fake_ffmpeg):
            with patch("soundnotes.core.api_chunk", side_effect=recognize):
                with self.assertRaises(SoundNotesError):
                    run_transcription(self.source, self.root, self.config)
            with patch("soundnotes.core.api_chunk", return_value="第二段") as api:
                result = run_transcription(self.source, self.root, self.config)
                self.assertEqual(api.call_count, 1)
            self.assertEqual(Path(result["text"]).read_text(encoding="utf-8"), "中文课程知识\n\n第二段\n")
            self.assertNotIn("中文课程知识", json.dumps(result))
            self.assertFalse(list((Path(result["text"]).parent / "audio").glob("*.wav")))
            self.assertEqual(self.source.read_bytes(), b"video fixture")
            cached = run_transcription(self.source, self.root, self.config)
            self.assertTrue(cached["cached"])
            self.assertNotIn("private-key", Path(result["result"]).read_text(encoding="utf-8"))
            with patch("soundnotes.core.api_chunk", return_value="重新转写") as repeated:
                forced = run_transcription(self.source, self.root, self.config, force=True)
                self.assertEqual(repeated.call_count, 2)
                self.assertFalse(forced["cached"])

    def test_worker_failure_does_not_publish_complete_result(self):
        self.config["mode"] = "local"
        self.config["local"] = {"python": "python", "model_path": str(self.root), "engine": "torch"}
        def process(command, **kwargs):
            if command[0] == "ffmpeg":
                return self.fake_ffmpeg(command, **kwargs)
            return subprocess.CompletedProcess(command, 1)
        with patch("soundnotes.core.executable", side_effect=lambda value: value), patch("soundnotes.core.subprocess.run", side_effect=process):
            with self.assertRaises(SoundNotesError):
                run_transcription(self.source, self.root, self.config)
        result = next((self.root / "jobs").glob("*/result.json"))
        self.assertEqual(json.loads(result.read_text())["status"], "incomplete")
        self.assertFalse(result.with_name("transcript.txt").exists())
        self.assertFalse(result.with_name(".lock").exists())

    def test_cli_failure_returns_nonzero_json(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--home", str(self.root), "doctor"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(output.getvalue())["ok"])

    def test_module_entrypoint_propagates_failure(self):
        result = subprocess.run([sys.executable, "-m", "soundnotes", "--home", str(self.root), "doctor"],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["ok"])

    def test_invalid_chunk_size_prevents_media_execution(self):
        self.config["chunk_seconds"] = 600
        with patch("soundnotes.core.executable", return_value="ffmpeg"), patch("soundnotes.core.subprocess.run") as process:
            with self.assertRaises(SoundNotesError):
                run_transcription(self.source, self.root, self.config)
            process.assert_not_called()

    def test_mlx_adapter_offline_and_completed_chunks_skipped(self):
        audio = self.root / "audio"
        texts = self.root / "chunks"
        audio.mkdir()
        texts.mkdir()
        (audio / "chunk-000000.wav").write_bytes(b"fixture")
        request = self.root / "worker.json"
        save_json(request, {"engine": "mlx", "model_path": str(self.root), "audio_dir": str(audio),
                            "text_dir": str(texts), "cache_dir": str(self.root / "cache")})
        from unittest.mock import Mock
        session = Mock()
        session.transcribe.return_value = SimpleNamespace(text="Mac 中文转写")
        factory = Mock(return_value=session)
        with patch.dict(sys.modules, {"mlx_qwen3_asr": SimpleNamespace(Session=factory)}), patch.object(sys, "argv", ["worker", str(request)]), patch.dict(os.environ):
            worker_main()
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
            worker_main()
        factory.assert_called_once_with(model=str(self.root))
        self.assertEqual(session.transcribe.call_count, 1)
        self.assertEqual((texts / "chunk-000000.txt").read_text(encoding="utf-8"), "Mac 中文转写")


if __name__ == "__main__":
    unittest.main()
