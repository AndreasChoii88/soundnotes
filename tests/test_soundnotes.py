import base64
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock, patch
import urllib.error
import wave

from soundnotes.cli import init_config, main
from soundnotes.core import ApiRateLimit, SoundNotesError, api_chunk, check_backend, load_config, run_transcription, transcribe_api_chunks


class SoundNotesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "课堂 video; name.mp4"
        self.source.write_bytes(b"video fixture")
        self.config = {"mode": "api", "ffmpeg": "ffmpeg", "chunk_seconds": 60,
                       "api": {"model": "qwen3-asr-flash", "url": "https://example.com/chat/completions", "key_env": "SOUNDNOTES_TEST_KEY"}}

    def make_wav(self, path, frames=48000):
        samples = b"\x11\x00" * frames
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(samples)
        return samples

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
        self.make_wav(audio)
        def opener(request, timeout):
            payload = json.loads(request.data)
            self.assertEqual(timeout, 180)
            self.assertEqual(request.get_header("Authorization"), "Bearer private-key")
            encoded = payload["messages"][0]["content"][0]["input_audio"]["data"]
            self.assertTrue(encoded.startswith("data:audio/wav;base64,"))
            self.assertEqual(base64.b64decode(encoded.split(",", 1)[1]), audio.read_bytes())
            return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "课堂文字"}}]}).encode())
        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}):
            self.assertEqual(api_chunk(audio, self.config, opener), "课堂文字")
            def failing(request, timeout):
                raise urllib.error.HTTPError(request.full_url, 401, "private-key", {}, io.BytesIO(b"private-key"))
            with self.assertRaises(SoundNotesError) as caught:
                api_chunk(audio, self.config, failing)
            self.assertNotIn("private-key", str(caught.exception))

    def test_api_pads_88_ms_tail_without_changing_source_audio(self):
        tail = self.root / "chunk-000039.wav"
        samples = self.make_wav(tail, frames=1403)
        original = tail.read_bytes()

        def opener(request, timeout):
            body = json.loads(request.data)
            encoded = body["messages"][0]["content"][0]["input_audio"]["data"]
            with wave.open(io.BytesIO(base64.b64decode(encoded.split(",", 1)[1])), "rb") as audio:
                self.assertEqual(audio.getnframes(), 32000)
                self.assertEqual(audio.readframes(1403), samples)
                self.assertEqual(audio.readframes(32000), bytes((32000 - 1403) * 2))
            return io.BytesIO(b'{"choices":[{"message":{"content":""}}]}')

        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}):
            self.assertEqual(api_chunk(tail, self.config, opener), "")
        self.assertEqual(tail.read_bytes(), original)

    def test_api_sends_opus_with_ogg_mime(self):
        audio = self.root / "chunk-000000.ogg"
        audio.write_bytes(b"OggS synthetic encoded audio")

        def opener(request, timeout):
            body = json.loads(request.data)
            encoded = body["messages"][0]["content"][0]["input_audio"]["data"]
            self.assertTrue(encoded.startswith("data:audio/ogg;base64,"))
            self.assertEqual(base64.b64decode(encoded.split(",", 1)[1]), audio.read_bytes())
            return io.BytesIO(b'{"choices":[{"message":{"content":"recognized"}}]}')

        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}):
            self.assertEqual(api_chunk(audio, self.config, opener), "recognized")

    def test_api_sends_transcription_prompt_as_context(self):
        audio = self.root / "chunk.wav"
        self.make_wav(audio)
        prompt = "第一行\n第二行"
        self.config["workflow"] = {"asr_prompt": prompt}

        def opener(request, timeout):
            body = json.loads(request.data)
            self.assertEqual(body["messages"][0], {
                "role": "system", "content": [{"type": "text", "text": prompt}],
            })
            self.assertEqual(body["messages"][1]["content"][0]["type"], "input_audio")
            return io.BytesIO(b'{"choices":[{"message":{"content":"transcribed"}}]}')

        with patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "private-key"}):
            self.assertEqual(api_chunk(audio, self.config, opener), "transcribed")

    def test_truncated_api_response_not_accepted(self):
        audio = self.root / "chunk.wav"
        self.make_wav(audio)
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
            if path.name == "chunk-000001.wav":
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

    def test_api_runs_three_segments_concurrently_and_merges_in_source_order(self):
        barrier = Barrier(3, timeout=3)

        def prepare(command, **kwargs):
            result = self.fake_ffmpeg(command, **kwargs)
            Path(command[-1].replace("%06d", "000002")).write_bytes(b"wav")
            return result

        def recognize(path, config):
            barrier.wait()
            return path.stem

        with (
            patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "key"}),
            patch("soundnotes.core.executable", return_value="ffmpeg"),
            patch("soundnotes.core.subprocess.run", side_effect=prepare),
            patch("soundnotes.core.api_chunk", side_effect=recognize),
        ):
            result = run_transcription(self.source, self.root, self.config)

        self.assertEqual(Path(result["text"]).read_text(encoding="utf-8").split(), [
            "chunk-000000", "chunk-000001", "chunk-000002",
        ])

    def test_opus_short_tail_uses_padded_wav_and_cache_tracks_bitrate_not_workers(self):
        self.config.update(audio_codec="opus", opus_bitrate=32, api_workers=6)
        commands = []

        def prepare(command, **kwargs):
            commands.append(command)
            if "segment" in command:
                for index in range(2):
                    Path(command[-1].replace("%06d", f"{index:06d}")).write_bytes(b"OggS")
            else:
                self.make_wav(Path(command[-1]), frames=1403)
            return subprocess.CompletedProcess(command, 0)

        with (
            patch.dict(os.environ, {"SOUNDNOTES_TEST_KEY": "key"}),
            patch("soundnotes.core.executable", return_value="ffmpeg"),
            patch("soundnotes.core.subprocess.run", side_effect=prepare),
            patch("soundnotes.core.api_chunk", side_effect=lambda path, config: path.stem) as api,
        ):
            first = run_transcription(self.source, self.root, self.config)
            self.assertFalse(first["cached"])
            self.assertCountEqual([call.args[0].suffix for call in api.call_args_list], [".ogg", ".wav"])
            self.assertIn("-compression_level", commands[0])
            self.assertEqual(commands[0][commands[0].index("-b:a") + 1], "32k")
            self.assertEqual(Path(first["text"]).read_text(), "chunk-000000\n\nchunk-000001\n")
            self.config["api_workers"] = 1
            self.assertTrue(run_transcription(self.source, self.root, self.config)["cached"])
            self.config["opus_bitrate"] = 48
            second = run_transcription(self.source, self.root, self.config)
            self.assertFalse(second["cached"])
            self.assertEqual(api.call_count, 4)
            self.assertNotEqual(first["result"], second["result"])

    def test_configured_api_workers_are_used(self):
        self.config["api_workers"] = 6
        chunks = [self.root / f"chunk-{index:06d}.wav" for index in range(6)]
        saved = self.root / "chunks"
        saved.mkdir()
        barrier = Barrier(6, timeout=5)

        def recognize(path, config):
            barrier.wait()
            return path.stem

        with patch("soundnotes.core.api_chunk", side_effect=recognize):
            transcribe_api_chunks(chunks, saved, self.config)
        self.assertEqual(len(list(saved.glob("*.txt"))), 6)

    def test_rate_limited_segment_retries_and_completed_segment_is_not_resent(self):
        first = self.root / "chunk-000000.wav"
        second = self.root / "chunk-000001.wav"
        saved = self.root / "chunks"
        saved.mkdir()

        def recognize(path, config):
            if path == first and recognize.first_attempt:
                recognize.first_attempt = False
                raise ApiRateLimit("0")
            return path.stem

        recognize.first_attempt = True
        with (
            patch("soundnotes.core.time.sleep"),
            patch("soundnotes.core.api_chunk", side_effect=recognize) as api,
        ):
            transcribe_api_chunks([first, second], saved, self.config)

        self.assertCountEqual([call.args[0] for call in api.call_args_list], [first, first, second])
        self.assertEqual((saved / "chunk-000000.txt").read_text(), first.stem)
        self.assertEqual((saved / "chunk-000001.txt").read_text(), second.stem)

    def test_unknown_mode_defaults_to_api_without_rewriting_settings(self):
        init_config(self.root)
        config_path = self.root / "config.toml"
        legacy = config_path.read_text().replace('mode = "api"', 'mode = "unknown"')
        config_path.write_text(legacy)
        self.assertEqual(load_config(self.root)["mode"], "api")
        self.assertEqual(load_config(self.root)["api"], self.config["api"] | {
            "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            "key_env": "DASHSCOPE_API_KEY",
        })
        self.assertEqual(config_path.read_text(), legacy)

    def test_local_mode_preserved_and_checked_before_processing(self):
        init_config(self.root)
        path = self.root / "config.toml"
        path.write_text(path.read_text().replace('mode = "api"', 'mode = "local"'))
        config = load_config(self.root)
        config["local"] = {"model_path": str(self.root / "missing")}
        self.assertEqual(config["mode"], "local")
        with patch("soundnotes.core.sys.platform", "win32"):
            with self.assertRaisesRegex(SoundNotesError, "Apple Silicon"):
                check_backend(config, "local")
        with patch("soundnotes.core.sys.platform", "darwin"):
            with self.assertRaisesRegex(SoundNotesError, "model folder"):
                check_backend(config, "local")
        self.assertFalse((self.root / "jobs").exists())

    def test_local_session_skips_saved_audio_and_waits_for_thermal_pressure(self):
        from soundnotes.core import transcribe_local_chunks
        mlx, foundation = Mock(), Mock()
        mlx.Session.return_value.transcribe.return_value.text = "new text"
        foundation.NSProcessInfo.processInfo.return_value.thermalState.side_effect = [2, 0]
        chunks = [self.root / "first.wav", self.root / "second.wav"]
        saved = self.root / "first.txt"
        saved.write_text("existing text")
        config = {"local": {"model_path": str(self.root)}, "workflow": {"asr_prompt": "context"}}
        with patch.dict(sys.modules, {"mlx_qwen3_asr": mlx, "Foundation": foundation}), \
                patch("soundnotes.core.time.sleep") as pause:
            transcribe_local_chunks(chunks, self.root, config)
            transcribe_local_chunks(chunks, self.root, config)
        pause.assert_called_once_with(10)
        mlx.Session.assert_called_once()
        mlx.Session.return_value.transcribe.assert_called_once_with(
            str(chunks[1]), language="Chinese", context="context")
        self.assertEqual(saved.read_text(), "existing text")
        self.assertEqual((self.root / "second.txt").read_text(), "new text")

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

    def test_invalid_audio_settings_prevent_paid_work(self):
        for setting, value in (("audio_codec", "mp3"), ("opus_bitrate", 0),
                               ("opus_bitrate", True), ("api_workers", 0),
                               ("api_workers", 13)):
            with self.subTest(setting=setting, value=value):
                config = self.config | {setting: value}
                with patch("soundnotes.core.executable", return_value="ffmpeg"), \
                        patch("soundnotes.core.subprocess.run") as process:
                    with self.assertRaises(SoundNotesError):
                        run_transcription(self.source, self.root, config)
                    process.assert_not_called()
                self.assertFalse((self.root / "jobs").exists())

if __name__ == "__main__":
    unittest.main()
