"""POST a finished SoundNotes transcript to a Grok Bot routine webhook."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


KEYCHAIN_ENDPOINT = "soundnotes-grok-webhook"
WEBHOOK_URL_ENV = "SOUNDNOTES_GROK_WEBHOOK_URL"
WEBHOOK_TOKEN_ENV = "SOUNDNOTES_GROK_WEBHOOK_TOKEN"
MISSING_CONFIG = "Add the Grok Bot routine URL and key in Settings first."
STATUS_MARKDOWN = "已发送到 Grok Bot\n"
REQUEST_TIMEOUT = 60


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


def normalize_webhook_token(value: str) -> str:
    text = (value or "").strip()
    if text.lower().startswith("authorization:"):
        text = text.split(":", 1)[1].strip()
    if text.lower().startswith("bearer "):
        text = text[7:].strip()
    return text


def parse_stdin(raw: str) -> tuple[str, str, str]:
    text = raw.strip()
    if not text:
        raise ValueError("empty input")
    # Protocol paragraph may precede the JSON packet.
    start = text.find("{")
    if start == -1:
        raise ValueError("missing JSON packet")
    payload = json.loads(text[start:])
    transcript = payload.get("transcript")
    prompt = payload.get("user_prompt")
    if not isinstance(transcript, str) or not isinstance(prompt, str):
        raise ValueError("transcript and user_prompt must be strings")
    title = payload.get("title", "")
    if title is None:
        title = ""
    if not isinstance(title, str):
        raise ValueError("title must be a string")
    return transcript, prompt, title


def post_transcript(url: str, token: str, transcript: str, prompt: str, title: str = "") -> int:
    url = (url or "").strip()
    token = normalize_webhook_token(token)
    if not url or not token:
        raise ValueError(MISSING_CONFIG)
    body = {"transcript": transcript, "user_prompt": prompt}
    if title.strip():
        body["title"] = title
    request = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            status = getattr(response, "status", None) or response.getcode()
            response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        try:
            error.read()
        except OSError:
            pass
        raise RuntimeError(f"Grok Bot webhook returned HTTP {status}.") from None
    except urllib.error.URLError as error:
        reason = error.reason
        if isinstance(reason, OSError):
            reason = reason.strerror or reason.__class__.__name__
        raise RuntimeError(f"Could not reach the Grok Bot webhook: {reason}") from None
    if status != 200:
        raise RuntimeError(f"Grok Bot webhook returned HTTP {status}.")
    return status


def main(argv: list[str] | None = None) -> int:
    raw = sys.stdin.read()
    try:
        transcript, prompt, title = parse_stdin(raw)
        post_transcript(
            os.environ.get(WEBHOOK_URL_ENV, ""),
            os.environ.get(WEBHOOK_TOKEN_ENV, ""),
            transcript,
            prompt,
            title,
        )
        result = {"markdown": STATUS_MARKDOWN, "publish_to_feishu": False}
    except (ValueError, TypeError, json.JSONDecodeError, RuntimeError, OSError) as error:
        print(f"soundnotes.grok_bridge: {error}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
