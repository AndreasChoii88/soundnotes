"""Install SoundNotes skills for Codex and/or DeepSeek Harness; no ASR model downloads."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
SKILL = "soundnotes-class-notes"


def atomic_write(path, text):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def install_skill(source, skills_dir, python, home):
    destination = skills_dir / SKILL
    if destination.is_symlink():
        raise ValueError("Refusing to replace a linked skill directory")
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("SKILL.md", "runtime.json", "SKILL.md.previous", "SKILL.md.tmp", "runtime.json.tmp"):
        if (destination / name).is_symlink():
            raise ValueError("Refusing to write through a linked skill file")
    content = (source / "skills" / SKILL / "SKILL.md").read_text(encoding="utf-8")
    current = destination / "SKILL.md"
    if current.exists() and current.read_text(encoding="utf-8") != content:
        shutil.copy2(current, destination / "SKILL.md.previous")
    atomic_write(current, content)
    atomic_write(destination / "runtime.json", json.dumps({
        "python": str(python.absolute()), "home": str(home.resolve()),
        "source": str(source.resolve()),
    }, ensure_ascii=False, indent=2) + "\n")
    return destination


def skill_roots(agent):
    roots = {}
    if agent in ("codex", "both"):
        roots["codex"] = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser().resolve() / "skills"
    if agent in ("deepseek", "both"):
        roots["deepseek"] = Path(os.environ.get("DSH_HOME", str(Path.home() / ".dsh"))).expanduser().resolve() / "skills"
    return roots


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("SOUNDNOTES_HOME", str(Path.home() / ".soundnotes"))))
    parser.add_argument("--app-dir", type=Path, help="Independent Python environment; defaults to <home>/app")
    parser.add_argument("--cli-only", action="store_true", help="Skip desktop GUI dependencies")
    parser.add_argument("--agent", choices=["codex", "deepseek", "both"], default="codex", help="Skill destination (default: codex)")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required")
    home = args.home.expanduser().resolve()
    app = (args.app_dir or home / "app").expanduser().resolve()
    try:
        home.mkdir(parents=True, exist_ok=True)
        if app.exists() and not (app / "pyvenv.cfg").is_file():
            raise ValueError("App directory already exists and is not a Python virtual environment; choose another --app-dir")
        if not app.exists():
            venv.EnvBuilder(with_pip=True).create(app)
        python = app / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.is_file():
            raise ValueError("App environment is incomplete; choose another --app-dir")
        package = str(ROOT) + ("" if args.cli_only else "[gui]")
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir", package], check=True)
        if not (home / "config.toml").exists():
            subprocess.run([str(python), "-I", "-m", "soundnotes", "--home", str(home), "init"], check=True)
        destinations = {agent: str(install_skill(ROOT, directory, python, home))
                        for agent, directory in skill_roots(args.agent).items()}
        print(json.dumps({"installed": True, "python": str(python), "home": str(home),
                          "skill": next(iter(destinations.values())), "skills": destinations}, ensure_ascii=False))
        print("Ask your selected agent to use soundnotes-class-notes with your video path.")
        print("DeepSeek Harness: enable filesystem skills and allow access to the media, runtime and CLI as needed.")
        print("Configure ASR/API in config.toml or GUI settings before first transcription.")
        print("Prerequisites (no models or paid requests were started):")
        for command in ("ffmpeg", "lark-cli"):
            print(f"  {command}: {shutil.which(command) or 'NOT FOUND; see README.md'}")
        print("SoundNotes configuration check:")
        status = subprocess.run([str(python), "-I", "-m", "soundnotes", "--home", str(home), "doctor"], check=False)
        if status.returncode:
            print("Installation complete; ASR configuration is not ready. Follow README.md before transcribing.")
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Installation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
