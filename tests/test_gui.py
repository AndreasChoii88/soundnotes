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
            self.assertEqual(self.api.choose_setting("ffmpeg"), str(self.home))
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

    def test_workflow_settings_are_separate_and_persist_verbatim(self):
        defaults = self.api.get_settings()
        self.assertEqual(defaults["ai_prompt"], "分层梳理笔记，分别输出markdown格式和导入飞书文档")
        self.assertIn("SoundNotes 转写轻校订", defaults["asr_prompt"])
        values = {"ffmpeg": "ffmpeg", "url": defaults["url"], "agent": "dsh",
                  "asr_prompt": " 第一行\n第二行 ", "ai_prompt": " 写成 Markdown\n "}
        with patch("soundnotes.gui.executable"), patch("soundnotes.gui.check_backend"):
            self.api.save_settings(values)
        new = DesktopApi(self.home).get_settings()
        self.assertEqual({key: new[key] for key in ("agent", "asr_prompt", "ai_prompt")},
                         {key: values[key] for key in ("agent", "asr_prompt", "ai_prompt")})

    def test_saving_settings_preserves_audio_speed_configuration(self):
        path = self.home / "config.toml"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("chunk_seconds = 60", "chunk_seconds = 60\naudio_codec = \"opus\"\nopus_bitrate = 32\napi_workers = 6"),
                        encoding="utf-8")
        settings = self.api.get_settings()
        with patch("soundnotes.gui.executable"), patch("soundnotes.gui.check_backend"):
            self.api.save_settings({"ffmpeg": settings["ffmpeg"], "url": settings["url"]})
        saved = load_config(self.home)
        self.assertEqual(saved["audio_codec"], "opus")
        self.assertEqual(saved["opus_bitrate"], 32)
        self.assertEqual(saved["api_workers"], 6)

    def test_handoff_sends_ai_prompt_and_does_not_duplicate_completed_run(self):
        with (patch("soundnotes.gui.agent_command", return_value=["alma"]),
              patch("soundnotes.gui.threading.Thread") as worker,
              patch("soundnotes.gui.process_notes", return_value={"status": "complete", "agent": "alma",
                                                                 "feishu_url": "https://test.feishu.cn/docx/example"}) as run):
            self.api.start_agent(self.job.name)
            self.assertEqual(self.api._agent_result(self.job.name)["status"], "running")
            with self.assertRaisesRegex(SoundNotesError, "Wait"):
                self.api.delete_job(self.job.name)
            task = worker.call_args.kwargs
            task["target"](*task["args"])
            self.assertEqual(run.call_args.args[2], "分层梳理笔记，分别输出markdown格式和导入飞书文档")
            self.assertEqual(run.call_args.args[3], self.job)
            self.api.start_agent(self.job.name)
            worker.assert_called_once()

    def test_interrupted_history_is_not_shown_as_processing(self):
        manifest = self.job / "result.json"
        record = json.loads(manifest.read_text())
        record.update(status="transcribing", pid=4321)
        save_json(manifest, record)
        lock = self.job / ".lock"
        lock.touch()
        os.utime(lock, (10, 10))
        with (patch("soundnotes.gui.sys.platform", "darwin"),
              patch("soundnotes.gui.os.kill", side_effect=ProcessLookupError)):
            self.assertEqual(self.api._records()[0]["status"], "incomplete")
        self.assertEqual(json.loads(manifest.read_text())["status"], "transcribing")

    def test_delete_permanently_removes_job_and_preserves_source(self):
        state = self.api.delete_job(self.job.name)

        self.assertEqual(state["history"], [])
        self.assertIsNone(state["job_id"])
        self.assertEqual(self.video.read_bytes(), b"fixture")
        self.assertEqual(list(self.job.parent.iterdir()), [])
        self.assertFalse((self.home / "trash").exists())

    def test_delete_rejects_active_job_and_restores_job_on_failure(self):
        with patch("soundnotes.gui.shutil.rmtree", side_effect=OSError("Cannot delete")) as remove:
            lock = self.job / ".lock"
            lock.touch()
            with self.assertRaisesRegex(SoundNotesError, "still being processed"):
                self.api.delete_job(self.job.name)
            remove.assert_not_called()
            lock.unlink()
            with self.assertRaisesRegex(OSError, "Cannot delete"):
                self.api.delete_job(self.job.name)
        self.assertTrue((self.job / "transcript.txt").is_file())
        self.assertFalse(lock.exists())

    def test_job_path_traversal_and_executable_open_rejected(self):
        with self.assertRaises(SoundNotesError):
            self.api.select_job("../../outside")
        with self.assertRaises(SoundNotesError):
            self.api.select_file(str(self.home / "malicious.exe"))
        self.api._selection = self.home / "program.exe"
        with self.assertRaises(SoundNotesError):
            self.api.open_item("video")

    def test_audio_picker_selects_audio_and_limits_the_native_dialog(self):
        audio = self.home / "课堂录音.M4A"
        audio.write_bytes(b"fixture")
        self.api._window = Mock()
        self.api._window.create_file_dialog.return_value = (str(audio),)
        webview = SimpleNamespace(FileDialog=SimpleNamespace(OPEN=1))

        with (
            patch.dict("sys.modules", {"webview": webview}),
            patch("soundnotes.gui.executable", side_effect=SoundNotesError("fixture")),
        ):
            state = self.api.choose_file("audio")

        filters = self.api._window.create_file_dialog.call_args.kwargs["file_types"]
        self.assertIn("*.m4a", filters[0])
        self.assertNotIn("*.mov", filters[0])
        self.assertEqual(state["source"], str(audio))
        self.assertEqual(state["preview"]["kind"], "audio")
        self.assertTrue(state["preview"]["exists"])
        self.assertIsNone(state["job_id"])

    def test_batch_import_processes_in_order_and_retries_only_failed_files(self):
        audio = self.home / "第二段.m4a"
        audio.write_bytes(b"fixture")
        self.api._window = Mock()
        self.api._window.create_file_dialog.return_value = (str(self.video), str(audio), str(audio))
        webview = SimpleNamespace(FileDialog=SimpleNamespace(OPEN=1))

        with (
            patch.dict("sys.modules", {"webview": webview}),
            patch.object(DesktopApi, "_preview", return_value={}),
            patch("soundnotes.gui.check_backend"),
            patch("soundnotes.gui.threading.Thread") as worker,
            patch.object(self.api, "_transcribe", side_effect=[SoundNotesError("failed"), (self.job.name, False), (self.job.name, True)]) as transcribe,
        ):
            state = self.api.choose_file()
            self.assertTrue(self.api._window.create_file_dialog.call_args.kwargs["allow_multiple"])
            self.assertEqual([item["name"] for item in state["batch"]], [self.video.name, audio.name])
            for expected in (["failed", "complete"], ["complete", "complete"]):
                self.api.start("api", force=True)
                task = worker.call_args.kwargs
                task["target"](*task["args"])
                self.assertEqual([item["status"] for item in self.api.get_state()["batch"]], expected)
            self.assertEqual([call.args[0] for call in transcribe.call_args_list],
                             [str(self.video), str(audio), str(self.video)])
            self.assertTrue(all(not call.args[2] for call in transcribe.call_args_list))

    def test_busy_prevents_second_task_and_history_change(self):
        self.api._busy = True
        with self.assertRaises(SoundNotesError):
            self.api.select_job(self.job.name)
        with self.assertRaises(SoundNotesError):
            self.api.select_file(str(self.video))

    def test_progress_identifies_the_active_job_before_it_is_selected_in_history(self):
        self.api._job = None
        self.api._busy = True
        self.api._process = SimpleNamespace(pid=4321)
        record = json.loads((self.job / "result.json").read_text())
        record.update(status="transcribing", pid=4321, chunk_count=5)
        save_json(self.job / "result.json", record)
        chunks = self.job / "chunks"
        chunks.mkdir()
        (chunks / "chunk-000000.txt").write_text("第一段", encoding="utf-8")

        with patch.object(self.api, "_preview", return_value={}):
            state = self.api.get_state()

        self.assertIsNone(state["job_id"])
        self.assertEqual(state["progress"], {
            "job_id": self.job.name, "done": 1, "total": 5, "stage": "transcribing",
        })

    def test_incomplete_error_and_saved_chunk_progress_survive_restart(self):
        record = json.loads((self.job / "result.json").read_text())
        record.update(status="incomplete", error="网络连接中断，已完成分段已保留。", chunk_count=5)
        save_json(self.job / "result.json", record)
        chunks = self.job / "chunks"
        chunks.mkdir()
        (chunks / "chunk-000000.txt").write_text("saved", encoding="utf-8")

        with patch.object(DesktopApi, "_preview", return_value={}):
            restarted = DesktopApi(self.home)
            state = restarted.get_state()

        self.assertEqual(state["error"], record["error"])
        self.assertEqual(state["progress"], {
            "job_id": self.job.name, "done": 1, "total": 5, "stage": "incomplete",
        })
        restarted._busy = True
        with patch.object(restarted, "_preview", return_value={}):
            self.assertEqual(restarted.get_state()["error"], "")

    def test_retry_progress_keeps_completed_count_without_showing_stale_error(self):
        self.api._busy = True
        self.api._process = SimpleNamespace(pid=4321)
        retry = {"chunk": "chunk-000001", "attempt": 1, "max_retries": 2,
                 "delay": 2, "reason": "网络连接中断"}
        record = json.loads((self.job / "result.json").read_text())
        record.update(status="transcribing", pid=4321, chunk_count=5,
                      error="previous failure", retry=retry)
        save_json(self.job / "result.json", record)
        chunks = self.job / "chunks"
        chunks.mkdir()
        (chunks / "chunk-000000.txt").write_text("saved", encoding="utf-8")

        with patch.object(self.api, "_preview", return_value={}):
            state = self.api.get_state()

        self.assertEqual(state["error"], "")
        self.assertEqual(state["progress"], {
            "job_id": self.job.name, "done": 1, "total": 5, "stage": "transcribing", "retry": retry,
        })
        record.pop("retry")
        save_json(self.job / "result.json", record)
        with patch.object(self.api, "_preview", return_value={}):
            self.assertNotIn("retry", self.api.get_state()["progress"])

    def test_first_and_batch_failures_select_exact_worker_record_and_preserve_progress(self):
        chunks = self.job / "chunks"
        chunks.mkdir()
        (chunks / "chunk-000000.txt").write_text("saved", encoding="utf-8")
        other = self.home / "jobs" / ("c" * 24 + "-" + "d" * 12)
        other.mkdir()
        save_json(other / "result.json", {
            "source": str(self.video), "status": "incomplete", "started_at": 1001, "pid": 9999,
        })

        for is_batch, output in ((False, b'{"ok":false,"error":"network error"}'), (True, b'invalid JSON')):
            with self.subTest(is_batch=is_batch):
                self.api._job = None
                self.api._busy = True
                item = {"source": str(self.video), "name": self.video.name, "status": "pending", "error": ""}
                self.api._batch = [item] if is_batch else []
                process = Mock(pid=4321, returncode=1)

                def communicate():
                    save_json(self.job / "result.json", {
                        "source": str(self.video), "status": "incomplete", "pid": 4321,
                        "started_at": 1000, "chunk_count": 5, "error": "saved failure",
                    })
                    return output, None

                process.communicate.side_effect = communicate
                with (patch("soundnotes.gui.time.time", return_value=1000),
                      patch("soundnotes.gui.subprocess.Popen", return_value=process),
                      patch.object(self.api, "_preview", return_value={})):
                    self.api._run(str(self.video), "api", False, {}, [item] if is_batch else [], False, is_batch)
                    state = self.api.get_state()

                self.assertEqual(state["job_id"], self.job.name)
                self.assertEqual(state["progress"]["done"], 1)
                self.assertEqual(state["progress"]["total"], 5)
                self.assertTrue(state["error"])
                self.assertFalse(state["busy"])
                if is_batch:
                    self.assertEqual(state["batch"][0]["job_id"], self.job.name)
                    self.assertEqual(state["batch"][0]["status"], "failed")

    def test_failure_does_not_select_old_job_with_reused_worker_pid(self):
        save_json(self.job / "result.json", {
            "source": str(self.video), "status": "incomplete", "started_at": 999, "pid": 4321,
        })
        self.api._job = None
        process = Mock(pid=4321, returncode=1)
        process.communicate.return_value = (b'{"ok":false,"error":"failure"}', None)
        with (patch("soundnotes.gui.time.time", return_value=1000),
              patch("soundnotes.gui.subprocess.Popen", return_value=process)):
            with self.assertRaises(SoundNotesError):
                self.api._transcribe(str(self.video), "api", False, {})
        self.assertIsNone(self.api._job)

    def test_legacy_incomplete_record_without_error_still_reports_saved_progress(self):
        save_json(self.job / "result.json", {
            "source": str(self.video), "status": "incomplete", "chunk_count": 5,
        })
        chunks = self.job / "chunks"
        chunks.mkdir()
        (chunks / "chunk-000000.txt").write_text("saved", encoding="utf-8")
        with patch.object(self.api, "_preview", return_value={}):
            state = self.api.select_job(self.job.name)
        self.assertEqual(state["error"], "")
        self.assertEqual(state["record"]["status"], "incomplete")
        self.assertEqual(state["progress"]["done"], 1)
        self.assertEqual(state["progress"]["total"], 5)

    def test_merged_batch_creates_ordered_downloadable_transcript_and_history_record(self):
        audio = self.home / "第二段 [录音].m4a"
        audio.write_bytes(b"fixture")
        second = self.home / "jobs" / ("c" * 24 + "-" + "d" * 12)
        second.mkdir()
        save_json(second / "result.json", {"source": str(audio), "status": "complete", "chunk_count": 2})
        (second / "transcript.txt").write_text("第二段正文", encoding="utf-8")

        with (
            patch.object(DesktopApi, "_preview", return_value={}),
            patch("soundnotes.gui.check_backend"),
            patch("soundnotes.gui.threading.Thread") as worker,
            patch.object(self.api, "_transcribe", side_effect=[(self.job.name, False), (second.name, False)]) as process,
        ):
            self.api.select_files([str(self.video), str(audio)])
            self.api.start("api", output="merge")
            task = worker.call_args.kwargs
            task["target"](*task["args"])
            state = self.api.get_state()
            self.assertTrue(state["record"]["merged"])
            self.assertEqual([row["id"] for row in state["history"]], [state["job_id"]])
            self.assertEqual(set(state["record"]["child_runs"]), {self.job.name, second.name})
            self.assertTrue((self.job / "transcript.txt").is_file())
            self.assertEqual(state["record"]["sources"], [str(self.video), str(audio)])
            self.assertEqual(state["record"]["chunk_count"], 3)
            self.assertEqual(process.call_count, 2)
            self.assertLess(state["text"].index(self.video.name), state["text"].index(audio.name))
            self.assertIn("第二段正文", Path(state["transcript"]).read_text(encoding="utf-8"))
            self.assertEqual(self.api.select_job(state["job_id"])["text"], state["text"])
            with self.assertRaises(SoundNotesError):
                self.api.start("api", force=True)

    def test_old_merge_matches_exact_record_only_and_preserves_source_files(self):
        folder = self.home / "jobs" / ("e" * 24 + "-" + "f" * 12)
        folder.mkdir()
        record = {"source": str(self.video), "sources": [str(self.video), "second.m4a"],
                  "status": "complete", "mode": "local", "merged": True,
                  "name": "merged", "started_at": 100, "finished_at": 120}
        save_json(folder / "result.json", record)
        body = (self.job / "transcript.txt").read_text()
        combined = folder / "transcript.txt"
        combined.write_text(self.video.name + "\n\n" + body + "\n\nsecond.m4a\n\nend\n")
        self.assertEqual([r["name"] for r in self.api._records()], ["merged"])
        self.assertEqual((self.job / "transcript.txt").read_text(), body)
        for change in ({"started_at": 101}, {"finished_at": 109}, {"mode": "api"},
                       {"status": "incomplete"}, {"child_runs": {}},
                       {"sources": ["/other/" + self.video.name]}):
            save_json(folder / "result.json", record | change)
            self.assertEqual(len(self.api._records()), 2, change)
        save_json(folder / "result.json", record)
        combined.write_text(self.video.name + "\n\ndifferent transcript\n")
        self.assertEqual(len(self.api._records()), 2)

    def test_cached_separate_file_stays_visible_and_cached_child_can_be_reopened_separately(self):
        audio = self.home / "second.m4a"
        audio.write_bytes(b"audio")
        second = self.home / "jobs" / ("c" * 24 + "-" + "d" * 12)
        second.mkdir()
        save_json(second / "result.json", {"source": str(audio), "status": "complete",
                  "started_at": 112, "finished_at": 115, "pid": 5})
        (second / "transcript.txt").write_text("second")
        with (patch.object(DesktopApi, "_preview", return_value={}),
              patch("soundnotes.gui.check_backend"), patch("soundnotes.gui.threading.Thread") as worker,
              patch.object(self.api, "_transcribe", side_effect=[(self.job.name, True),
                           (second.name, False), (second.name, True)])):
            self.api.select_files([str(self.video), str(audio)])
            self.api.start("local", output="merge")
            self.assertTrue(self.api.get_state()["active_merge"]["time"])
            args = worker.call_args.kwargs
            args["target"](*args["args"])
            state = self.api.get_state()
            self.assertIsNone(state["active_merge"])
            self.assertEqual({r["id"] for r in state["history"]}, {state["job_id"], self.job.name})
            self.api.select_file(str(audio))
            self.api.start("local")
            args = worker.call_args.kwargs
            args["target"](*args["args"])
            self.assertEqual(len(self.api._records()), 3)
            self.assertEqual(len(DesktopApi(self.home)._records()), 3)

    def test_merge_retry_hides_only_its_completed_runs(self):
        audio = self.home / "second.m4a"
        audio.write_bytes(b"audio")
        second = self.home / "jobs" / ("c" * 24 + "-" + "d" * 12)
        second.mkdir()
        record = {"source": str(audio), "status": "complete", "started_at": 130,
                  "finished_at": 140, "pid": 6, "mode": "local"}
        save_json(second / "result.json", record)
        (second / "transcript.txt").write_text("second")
        with (patch.object(DesktopApi, "_preview", return_value={}),
              patch("soundnotes.gui.check_backend"), patch("soundnotes.gui.threading.Thread") as worker,
              patch.object(self.api, "_transcribe", side_effect=[(self.job.name, False),
                           SoundNotesError("failed"), (second.name, False)])):
            self.api.select_files([str(self.video), str(audio)])
            for count in (2, 1):
                self.api.start("local", output="merge")
                args = worker.call_args.kwargs
                args["target"](*args["args"])
                self.assertEqual(len(self.api._records()), count)
            save_json(second / "result.json", record | {"started_at": 200, "finished_at": 210})
            self.assertEqual(len(self.api._records()), 2)

    def test_keychain_restores_key_without_saving_plaintext_and_binds_it_to_endpoint(self):
        values = {"ffmpeg": "ffmpeg", "url": "https://example.com/chat/completions", "key": "test-session-only-secret"}
        saved = {}

        def save_key(home, endpoint, key):
            saved[home, endpoint] = key

        def read_key(home, endpoint):
            return saved.get((home, endpoint), "")

        with (
            patch.dict(os.environ, {}, clear=True),
            patch("soundnotes.gui.sys.platform", "darwin"),
            patch("soundnotes.gui.executable", return_value="ffmpeg"),
            patch("soundnotes.gui._save_keychain", side_effect=save_key) as write,
            patch("soundnotes.gui._read_keychain", side_effect=read_key),
            patch.object(DesktopApi, "_preview", return_value={}),
        ):
            expected_key, endpoint = values["key"], values["url"]
            result = self.api.save_settings(values)
            self.assertTrue(result["keychain_saved"])
            self.assertNotIn(expected_key, (self.home / "config.toml").read_text(encoding="utf-8"))
            self.assertNotIn("DASHSCOPE_API_KEY", os.environ)

            reopened = DesktopApi(self.home)
            self.assertTrue(reopened.get_settings()["api_ready"])
            reopened.check_environment()
            before = (self.home / "config.toml").read_bytes()
            with self.assertRaises(SoundNotesError):
                reopened.save_settings(dict(values, url="https://other.example.com", key=""))
            with self.assertRaises(SoundNotesError):
                reopened.save_settings(dict(values, url="http://example.com", key="replacement"))
            write.side_effect = SoundNotesError("Keychain unavailable")
            with self.assertRaisesRegex(SoundNotesError, "Keychain unavailable"):
                reopened.save_settings(dict(values, key="replacement"))
            self.assertEqual(before, (self.home / "config.toml").read_bytes())
            self.assertEqual(reopened._key_for(load_config(self.home)), expected_key)
            self.assertEqual(saved[self.home, endpoint], expected_key)

    def test_export_restricts_destination_extension(self):
        fake = SimpleNamespace(FileDialog=SimpleNamespace(SAVE=1))
        destination = self.home / "unexpected.py"
        self.api._window = Mock()
        self.api._window.create_file_dialog.return_value = str(destination)
        with patch.dict("sys.modules", {"webview": fake}):
            with self.assertRaises(SoundNotesError):
                self.api.export_text("txt")
        self.assertFalse(destination.exists())

    def test_grok_webhook_settings_persist_url_and_keep_keychain_token(self):
        fake_url = "https://example.test/automations/webhook/test"
        fake_token = "test-webhook-token"
        saved = {}

        def save_key(home, endpoint, key):
            saved[home, endpoint] = key

        def read_key(home, endpoint):
            return saved.get((home, endpoint), "")

        values = {
            "ffmpeg": "ffmpeg",
            "url": self.api.get_settings()["url"],
            "agent": "grok",
            "grok_webhook_url": "  " + fake_url + "  ",
            "grok_webhook_key": "Authorization: Bearer " + fake_token,
        }
        with (
            patch("soundnotes.gui.sys.platform", "darwin"),
            patch("soundnotes.gui.executable", return_value="ffmpeg"),
            patch("soundnotes.gui.check_backend"),
            patch("soundnotes.gui._save_keychain", side_effect=save_key),
            patch("soundnotes.gui._read_keychain", side_effect=read_key),
            patch.object(DesktopApi, "_preview", return_value={}),
        ):
            first = self.api.save_settings(values)
            self.assertTrue(first["grok_webhook_configured"])
            settings = self.api.get_settings()
            self.assertEqual(settings["grok_webhook_url"], fake_url)
            self.assertTrue(settings["grok_webhook_configured"])
            self.assertNotIn("grok_webhook_key", settings)
            self.assertNotIn(fake_token, [value for value in settings.values() if isinstance(value, str)])
            config_text = (self.home / "config.toml").read_text(encoding="utf-8")
            self.assertIn(fake_url, config_text)
            self.assertNotIn(fake_token, config_text)

            again = self.api.save_settings({
                "ffmpeg": "ffmpeg",
                "url": values["url"],
                "agent": "grok",
                "asr_prompt": settings["asr_prompt"],
                "ai_prompt": settings["ai_prompt"],
                "grok_path": "",
                "grok_webhook_url": fake_url,
                "grok_webhook_key": "",
            })
            self.assertTrue(again["grok_webhook_configured"])
            self.assertEqual(saved[self.home, "soundnotes-grok-webhook"], fake_token)
            self.assertEqual(DesktopApi(self.home).get_settings()["grok_webhook_url"], fake_url)

    def test_grok_handoff_injects_webhook_env_without_exposing_the_key(self):
        fake_url = "https://example.test/automations/webhook/test"
        fake_token = "test-webhook-token"
        saved = {(self.home, "soundnotes-grok-webhook"): fake_token}
        with (self.home / "config.toml").open("a", encoding="utf-8") as stream:
            stream.write("\n[workflow]\n")
            stream.write('agent = "grok"\n')
            stream.write('grok_webhook_url = "%s"\n' % fake_url)

        with (
            patch("soundnotes.gui.sys.platform", "darwin"),
            patch("soundnotes.gui._read_keychain", side_effect=lambda home, endpoint: saved.get((home, endpoint), "")),
            patch("soundnotes.gui.threading.Thread") as worker,
            patch("soundnotes.gui.process_notes", return_value={"status": "complete", "agent": "grok"}),
            patch.object(DesktopApi, "_preview", return_value={}),
        ):
            settings = self.api.get_settings()
            self.assertTrue(settings["grok_webhook_configured"])
            self.assertNotIn(fake_token, json.dumps(settings, ensure_ascii=False))
            self.api.start_agent(self.job.name)
            task = worker.call_args.kwargs
            environment = task["args"][6]
            self.assertEqual(environment["SOUNDNOTES_GROK_WEBHOOK_URL"], fake_url)
            self.assertEqual(environment["SOUNDNOTES_GROK_WEBHOOK_TOKEN"], fake_token)


if __name__ == "__main__":
    unittest.main()
