"""Repository invariant tests: zero-dependency core, skill/command frontmatter, version sync."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "murmurs"


class PackagingAndInvariantsTest(unittest.TestCase):
    def test_core_modules_only_import_stdlib(self):
        stdlib = sys.stdlib_module_names | {"murmurs"}
        for py in sorted(SRC.glob("*.py")):
            if py.name == "mcp_server.py":
                continue
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, stdlib, f"{py.name} imports non-stdlib module {top!r}")
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    self.assertIn(top, stdlib, f"{py.name} imports non-stdlib module {top!r}")

    def test_version_matches_pyproject(self):
        if str(ROOT / "src") not in sys.path:
            sys.path.insert(0, str(ROOT / "src"))
        from murmurs import __version__

        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', text)

    def test_commands_and_skill_frontmatter(self):
        commands = sorted((ROOT / "commands").glob("*.md"))
        self.assertGreaterEqual(len(commands), 4)
        for cmd in commands:
            body = cmd.read_text(encoding="utf-8")
            self.assertTrue(body.startswith("---\n"), f"{cmd.name} missing YAML frontmatter")
            self.assertIn("description:", body.split("---", 2)[1])
            self.assertIn("$ARGUMENTS", body)

        skill = (ROOT / "skills" / "apple-voice-memos" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith("---\n"))
        fm = skill.split("---", 2)[1]
        self.assertIn("name: apple-voice-memos", fm)
        self.assertIn("description:", fm)

    def test_required_oss_files_exist(self):
        for rel in (
            "LICENSE",
            "README.md",
            "CHANGELOG.md",
            "ROADMAP.md",
            "CONTRIBUTING.md",
            "CONTRIBUTORS.md",
            "CODE_OF_CONDUCT.md",
            "SECURITY.md",
            "AGENTS.md",
            "robots.txt",
            "assets/header.png",
            ".github/dependabot.yml",
            ".github/workflows/ci.yml",
            ".github/workflows/publish.yml",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"Missing expected repo file: {rel}")


if __name__ == "__main__":
    unittest.main()
