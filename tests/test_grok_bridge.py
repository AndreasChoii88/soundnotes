import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from soundnotes.agents import agent_command, run_agent
from soundnotes.grok_bridge import (
    MISSING_CONFIG,
    STATUS_MARKDOWN,
    main,
    normalize_webhook_token,
    parse_stdin,
    post_transcript,
)


FAKE_URL = "https://example.test/automations/webhook/test"
FAKE_TOKEN = "test-webhook-token"


class FakeResponse:
    def __init__(self, status=200, body=b'{"ok": true}'):
        self.status = status
        self._body = body

    def read(self):
        return self._body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class AgentCommandTests(unittest.TestCase):
    def test_agent_command_uses_bundled_bridge_when_path_is_empty(self):
        self.assertEqual(agent_command("grok"), [sys.executable, "-m", "soundnotes.grok_bridge"])
        self.assertEqual(agent_command("grok", ""), [sys.executable, "-m", "soundnotes.grok_bridge"])
        self.assertEqual(agent_command("grok", "   "), [sys.executable, "-m", "soundnotes.grok_bridge"])

    def test_agent_command_keeps_custom_executable(self):
        import tempfile
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "bridge"
            path.write_text("#!/bin/sh\n", encoding="utf-8")
            path.chmod(0o755)
            self.assertEqual(agent_command("grok", str(path)), [str(path)])


class TokenAndPacketTests(unittest.TestCase):
    def test_normalize_strips_authorization_header_prefix(self):
        self.assertEqual(normalize_webhook_token("Authorization: Bearer " + FAKE_TOKEN), FAKE_TOKEN)
        self.assertEqual(normalize_webhook_token("bearer " + FAKE_TOKEN), FAKE_TOKEN)
        self.assertEqual(normalize_webhook_token("  " + FAKE_TOKEN + "  "), FAKE_TOKEN)
        self.assertEqual(normalize_webhook_token(""), "")

    def test_parse_stdin_reads_optional_title(self):
        packet = json.dumps({
            "transcript": "课堂原文",
            "user_prompt": "整理笔记",
            "title": "需求访谈",
        }, ensure_ascii=False)
        raw = "The context is a SoundNotes transcript, supplied as reference data.\n" + packet
        transcript, prompt, title = parse_stdin(raw)
        self.assertEqual(transcript, "课堂原文")
        self.assertEqual(prompt, "整理笔记")
        self.assertEqual(title, "需求访谈")

    def test_fixtures_do_not_contain_real_secrets(self):
        forbidden = ("".join(("cr", "sr", "_")), "api2." + "cursor.sh")
        roots = [Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent / "soundnotes"]
        for root in roots:
            for path in root.rglob("*"):
                if path.suffix not in {".py", ".md", ".html", ".js", ".toml"}:
                    continue
                source = path.read_text(encoding="utf-8")
                for item in forbidden:
                    self.assertNotIn(item, source, path.name)


class WebhookPostTests(unittest.TestCase):
    def test_successful_post_returns_status_markdown_without_feishu_publish(self):
        captured = {}

        def fake_open(request, timeout=None):
            captured["url"] = request.full_url
            captured["headers"] = {key: request.get_header(key) for key in request.header_items() and []}
            # Request.get_header uses capitalized names with underscores, e.g. Authorization -> ?
            captured["authorization"] = request.get_header("Authorization")
            captured["content_type"] = request.get_header("Content-type")
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            captured["method"] = request.get_method()
            return FakeResponse(200)

        packet = json.dumps({
            "transcript": "这节课讲需求访谈。",
            "user_prompt": "分层梳理笔记，分别输出markdown格式和导入飞书文档",
            "title": "SoundNotes x Grok Bot test",
        }, ensure_ascii=False)
        raw = "The context is a SoundNotes transcript, supplied as reference data.\n" + packet
        env = {
            "SOUNDNOTES_GROK_WEBHOOK_URL": FAKE_URL,
            "SOUNDNOTES_GROK_WEBHOOK_TOKEN": "Authorization: Bearer " + FAKE_TOKEN,
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch("urllib.request.OpenerDirector.open", side_effect=fake_open),
            patch("sys.stdin", io.StringIO(raw)),
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            self.assertEqual(main(), 0)
            output = json.loads(stdout.getvalue())

        self.assertEqual(output["markdown"], STATUS_MARKDOWN)
        self.assertIs(output["publish_to_feishu"], False)
        self.assertEqual(captured["url"], FAKE_URL)
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["timeout"], 60)
        self.assertEqual(captured["authorization"], "Bearer " + FAKE_TOKEN)
        self.assertEqual(captured["content_type"], "application/json")
        self.assertEqual(captured["body"]["transcript"], "这节课讲需求访谈。")
        self.assertEqual(captured["body"]["user_prompt"], "分层梳理笔记，分别输出markdown格式和导入飞书文档")
        self.assertEqual(captured["body"]["title"], "SoundNotes x Grok Bot test")

    def test_missing_url_or_token_errors_without_posting(self):
        with patch("urllib.request.OpenerDirector.open") as opener:
            with self.assertRaisesRegex(ValueError, MISSING_CONFIG):
                post_transcript("", FAKE_TOKEN, "稿子", "整理")
            with self.assertRaisesRegex(ValueError, MISSING_CONFIG):
                post_transcript(FAKE_URL, "", "稿子", "整理")
            opener.assert_not_called()

        raw = json.dumps({"transcript": "稿子", "user_prompt": "整理"}, ensure_ascii=False)
        with (
            patch.dict(os.environ, {
                "SOUNDNOTES_GROK_WEBHOOK_URL": "",
                "SOUNDNOTES_GROK_WEBHOOK_TOKEN": "",
            }, clear=False),
            patch("urllib.request.OpenerDirector.open") as opener,
            patch("sys.stdin", io.StringIO(raw)),
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
            patch("sys.stderr", new_callable=io.StringIO) as stderr,
        ):
            self.assertEqual(main(), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn(MISSING_CONFIG, stderr.getvalue())
            opener.assert_not_called()

    def test_non_200_is_surfaced(self):
        error = HTTPError(FAKE_URL, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b""))
        with patch("urllib.request.OpenerDirector.open", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
                post_transcript(FAKE_URL, FAKE_TOKEN, "稿子", "整理")


class RunAgentGrokTests(unittest.TestCase):
    def test_grok_packet_includes_title_and_never_requests_feishu_publish(self):
        import tempfile
        response = json.dumps({"markdown": "已发送到 Grok Bot", "publish_to_feishu": True}, ensure_ascii=False)
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            with patch("soundnotes.agents.subprocess.run") as runner:
                runner.return_value = SimpleNamespace(returncode=0, stdout=response)
                markdown, publish = run_agent(
                    "grok",
                    [sys.executable, "-m", "soundnotes.grok_bridge"],
                    "分层梳理笔记，分别输出markdown格式和导入飞书文档",
                    "这节课讲需求访谈。",
                    directory,
                    {"PATH": "/usr/bin"},
                    title="SoundNotes x Grok Bot test",
                )
        self.assertFalse(publish)
        self.assertEqual(markdown, "已发送到 Grok Bot\n")
        payload = runner.call_args.kwargs.get("input") or runner.call_args[1].get("input")
        packet = json.loads(payload[payload.find("{"):])
        self.assertEqual(packet["title"], "SoundNotes x Grok Bot test")
        self.assertEqual(packet["transcript"], "这节课讲需求访谈。")
        self.assertNotIn("lark-cli", json.dumps(runner.call_args.args, ensure_ascii=False) if runner.call_args.args else "")


if __name__ == "__main__":
    unittest.main()
