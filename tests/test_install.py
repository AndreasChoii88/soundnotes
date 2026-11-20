import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("installer", Path(__file__).resolve().parents[1] / "install.py")
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def test_agent_targets_respect_independent_home_overrides(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.dict(installer.os.environ, {"CODEX_HOME": str(root / "codex"), "DSH_HOME": str(root / "harness")}):
                codex = root.resolve() / "codex" / "skills"
                harness = root.resolve() / "harness" / "skills"
                self.assertEqual(installer.skill_roots("codex"), {"codex": codex})
                self.assertEqual(installer.skill_roots("deepseek"), {"deepseek": harness})
                self.assertEqual(installer.skill_roots("both"), {"codex": codex, "deepseek": harness})

    def test_default_deepseek_home(self):
        with patch.dict(installer.os.environ):
            installer.os.environ.pop("DSH_HOME", None)
            self.assertEqual(installer.skill_roots("deepseek"), {"deepseek": (Path.home() / ".dsh").resolve() / "skills"})

    def test_reinstall_preserves_configuration_and_reports_unready_backend(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            home = root / "data"
            home.mkdir()
            config = home / "config.toml"
            config.write_text("existing user config", encoding="utf-8")
            app = root / "app"
            app.mkdir()
            (app / "pyvenv.cfg").write_text("fixture")
            python = app / ("Scripts/python.exe" if installer.os.name == "nt" else "bin/python")
            python.parent.mkdir(exist_ok=True)
            python.touch()
            with patch.dict(installer.os.environ, {"CODEX_HOME": str(root / "codex"), "DSH_HOME": str(root / "harness")}), \
                 patch.object(installer.subprocess, "run") as run:
                run.return_value.returncode = 1
                self.assertEqual(installer.main(["--home", str(home), "--app-dir", str(app), "--cli-only", "--agent", "both"]), 0)
            self.assertEqual(config.read_text(), "existing user config")
            self.assertEqual(len(run.call_args_list), 2)
            self.assertEqual(run.call_args_list[-1].args[0][-1], "doctor")
            codex_binding = json.loads((root / "codex/skills" / installer.SKILL / "runtime.json").read_text())
            harness_binding = json.loads((root / "harness/skills" / installer.SKILL / "runtime.json").read_text())
            self.assertEqual(codex_binding, harness_binding)

    def test_portable_binding_and_custom_skill_backup(self):
        with tempfile.TemporaryDirectory(prefix="Sound Notes ") as folder:
            root = Path(folder)
            source = root / "source"
            source_skill = source / "skills" / installer.SKILL
            source_skill.mkdir(parents=True)
            (source_skill / "SKILL.md").write_text("new instructions", encoding="utf-8")
            target = root / "codex" / "skills" / installer.SKILL
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("custom instructions", encoding="utf-8")
            python = root / "app" / "python"
            home = root / "课堂数据"
            destination = installer.install_skill(source, target.parent, python, home)
            self.assertEqual((destination / "SKILL.md.previous").read_text(), "custom instructions")
            binding = json.loads((destination / "runtime.json").read_text(encoding="utf-8"))
            self.assertEqual(binding["home"], str(home.resolve()))
            self.assertEqual(binding["python"], str(python.absolute()))
            installer.install_skill(source, target.parent, python, home)
            self.assertEqual((destination / "SKILL.md.previous").read_text(), "custom instructions")

    def test_linked_skill_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            outside = root / "outside"
            outside.mkdir()
            skills = root / "skills"
            skills.mkdir()
            try:
                (skills / installer.SKILL).symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("Symlink permission unavailable")
            with self.assertRaises(ValueError):
                installer.install_skill(root, skills, root / "python", root / "home")
            self.assertEqual(list(outside.iterdir()), [])

    def test_virtualenv_interpreter_symlink_keeps_environment_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source_skill = root / "skills" / installer.SKILL
            source_skill.mkdir(parents=True)
            (source_skill / "SKILL.md").write_text("instructions", encoding="utf-8")
            system_python = root / "system-python"
            system_python.write_text("fixture")
            interpreter = root / "venv-python"
            try:
                interpreter.symlink_to(system_python)
            except OSError:
                self.skipTest("Symlink permission unavailable")
            destination = installer.install_skill(root, root / "codex-skills", interpreter, root / "data")
            binding = json.loads((destination / "runtime.json").read_text())
            self.assertEqual(binding["python"], str(interpreter.absolute()))
