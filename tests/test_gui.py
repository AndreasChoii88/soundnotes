import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from soundnotes.cli import init_config
from soundnotes.core import SoundNotesError, load_config, save_json
from soundnotes.gui import DesktopApi


class DesktopTests(unittest.TestCase):
    def test_language_persists_without_backend_configuration_or_transcript_changes(self):
        before = (self.home / "config.toml").read_bytes()
        original = (self.job / "transcript.txt").read_bytes()
        self.assertEqual(self.api._language, "en")
        self.api.set_language("zh-CN")
        with patch.object(DesktopApi, "_preview", return_value={}):
            other = DesktopApi(self.home)
            self.assertEqual(other.get_state()["language"], "zh-CN")
        self.assertEqual((self.home / "config.toml").read_bytes(), before)
        self.assertEqual((self.job / "transcript.txt").read_bytes(), original)
        with self.assertRaises(SoundNotesError):
            self.api.set_language(["en"])

    def test_corrupt_language_preference_falls_back_to_english(self):
        save_json(self.home / "preferences.json", {"language": []})
        with patch.object(DesktopApi, "_preview", return_value={}):
            self.assertEqual(DesktopApi(self.home)._language, "en")

    def test_environment_check_and_path_picker_boundary(self):
        with patch("soundnotes.gui.executable", return_value="ffmpeg"), patch("soundnotes.gui.check_backend") as check:
            self.assertTrue(self.api.check_environment()["ok"])
            check.assert_called_once()
        fake = SimpleNamespace(FileDialog=SimpleNamespace(FOLDER=2, OPEN=1))
        self.api._window = Mock()
        self.api._window.create_file_dialog.return_value = (str(self.home),)
        with patch.dict("sys.modules", {"webview": fake}):
            self.assertEqual(self.api.choose_setting("model_path"), str(self.home))
            with self.assertRaises(SoundNotesError):
                self.api.choose_setting("key")
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        init_config(self.home)
        self.job = self.home / "jobs" / ("a" * 24 + "-" + "b" * 12)
        self.job.mkdir(parents=True)
        self.video = self.home / "课堂.mp4"
        self.video.write_bytes(b"fixture")
        save_json(self.job / "result.json", {"source": str(self.video), "status": "complete",
                  "mode": "local", "started_at": 100, "finished_at": 110, "chunk_count": 1})
        (self.job / "transcript.txt").write_text('<script>alert("not executed")</script>课堂原文', encoding="utf-8")
        (self.job / "transcript.md").write_text("课堂原文", encoding="utf-8")
        with patch.object(DesktopApi, "_preview", return_value={"exists": True, "poster": "", "duration": "00:10"}):
            self.api = DesktopApi(self.home)

    def test_latest_history_loaded_as_plain_text_without_secret(self):
        with patch.object(self.api, "_preview", return_value={}):
            state = self.api.get_state()
        self.assertEqual(state["job_id"], self.job.name)
        self.assertIn('<script>', state["text"])
        self.assertNotIn("key", state)

    def test_job_path_traversal_and_executable_open_rejected(self):
        with self.assertRaises(SoundNotesError):
            self.api.select_job("../../outside")
        with self.assertRaises(SoundNotesError):
            self.api.select_file(str(self.home / "malicious.exe"))
        self.api._selection = self.home / "program.exe"
        with self.assertRaises(SoundNotesError):
            self.api.open_item("video")

    def test_busy_prevents_second_task_and_history_change(self):
        self.api._busy = True
        with self.assertRaises(SoundNotesError):
            self.api.select_job(self.job.name)
        with self.assertRaises(SoundNotesError):
            self.api.select_file(str(self.video))

    def test_session_key_not_persisted_and_failed_settings_roll_back(self):
        values = {"mode": "api", "engine": "torch", "python": "python", "model_path": str(self.home),
                  "ffmpeg": "ffmpeg", "url": "https://example.com/chat/completions", "key": "test-session-only-secret"}
        with patch.dict(os.environ), patch("soundnotes.gui.executable", return_value="ffmpeg"):
            result = self.api.save_settings(values)
            self.assertTrue(result["session_key"])
            self.assertNotIn(values["key"], (self.home / "config.toml").read_text(encoding="utf-8"))
            self.assertEqual(os.environ["DASHSCOPE_API_KEY"], values["key"])
            before = (self.home / "config.toml").read_bytes()
            values.update(url="http://example.com", key="replacement")
            with self.assertRaises(SoundNotesError):
                self.api.save_settings(values)
            self.assertEqual(before, (self.home / "config.toml").read_bytes())
            self.assertEqual(os.environ["DASHSCOPE_API_KEY"], "test-session-only-secret")

    def test_export_restricts_destination_extension(self):
        fake = SimpleNamespace(FileDialog=SimpleNamespace(SAVE=1))
        destination = self.home / "unexpected.py"
        self.api._window = Mock()
        self.api._window.create_file_dialog.return_value = str(destination)
        with patch.dict("sys.modules", {"webview": fake}):
            with self.assertRaises(SoundNotesError):
                self.api.export_text("txt")
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
