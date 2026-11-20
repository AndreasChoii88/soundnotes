import argparse
import json
import os
from pathlib import Path
import platform
import sys

from . import __version__
from .core import SoundNotesError, check_backend, executable, load_config, run_transcription


def init_config(home):
    home.mkdir(parents=True, exist_ok=True)
    config = home / "config.toml"
    engine = "mlx" if sys.platform == "darwin" and platform.machine() == "arm64" else "torch"
    content = f'''mode = "local"
ffmpeg = "ffmpeg"
chunk_seconds = 60

[local]
engine = "{engine}"
python = {json.dumps(sys.executable, ensure_ascii=False)}
model_path = ""

[api]
model = "qwen3-asr-flash"
url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
key_env = "DASHSCOPE_API_KEY"
'''
    try:
        with config.open("x", encoding="utf-8") as stream:
            stream.write(content)
    except FileExistsError:
        raise SoundNotesError("config.toml already exists; it was not overwritten.") from None
    return {"ok": True, "config": str(config), "next": "Edit local model_path/python and ffmpeg; or select api and set DASHSCOPE_API_KEY."}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="soundnotes", description="Transcribe locally; let Codex summarize and publish.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("SOUNDNOTES_HOME", str(Path.home() / ".soundnotes"))))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create configuration without storing any API key")
    commands.add_parser("doctor", help="Check configured paths and prerequisites without paid calls")
    transcribe = commands.add_parser("transcribe", help="Video/audio to transcript; prints paths, not the full text")
    transcribe.add_argument("source", type=Path)
    transcribe.add_argument("--mode", choices=["local", "api"])
    transcribe.add_argument("--keep-audio", action="store_true")
    transcribe.add_argument("--force", action="store_true", help="Transcribe all chunks again; API mode may incur fresh charges")
    args = parser.parse_args(argv)
    try:
        home = args.home.expanduser().resolve()
        if args.command == "init":
            result = init_config(home)
        else:
            config = load_config(home)
            if args.command == "doctor":
                ffmpeg = executable(config.get("ffmpeg", "ffmpeg"))
                check_backend(config, config["mode"])
                result = {"ok": True, "version": __version__, "mode": config["mode"],
                          "ffmpeg": ffmpeg, "home": str(home),
                          "note": "Path/config check only; does not load the model or make an API request."}
            else:
                result = run_transcription(args.source, home, config, args.mode, args.keep_audio, args.force)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": "Interrupted; completed chunks are retained."}))
        return 130
    except (SoundNotesError, OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
