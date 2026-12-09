"""Unit tests for murmurs.cli and murmurs.__main__ (100% synthetic data)."""
import builtins
import io
import json
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import create_synthetic_library

from murmurs import __version__, cli


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = create_synthetic_library(Path(self.tmp.name))
        self.cache = Path(self.tmp.name) / "cache"
        self.base = ["--library", str(self.lib), "--cache", str(self.cache)]

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, args: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_version_flag(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            cli.main(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn(__version__, out.getvalue())

    def test_status_list_search_show_export(self):
        code, out, err = self._run([*self.base, "status"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["recordings"], 3)

        code, out, _ = self._run([*self.base, "list", "--folder", "Ideas", "--limit", "5"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["total"], 1)

        code, out, _ = self._run([*self.base, "search", "roofer monday"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["memos_matched"], 1)

        code, out, _ = self._run([*self.base, "show", "Roof plan", "--start", "5"])
        self.assertEqual(code, 0)
        self.assertIn("Roof plan", out)
        self.assertIn("Call the roofer Monday.", out)

        code, out, _ = self._run([*self.base, "show", "Tap"])
        self.assertEqual(code, 0)
        self.assertIn("(no transcript)", out)

        code, out, _ = self._run([*self.base, "show", "Roof plan", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["speakers"], "not identified")

        # Markdown, SRT, and WebVTT show formats (with and without time slicing)
        code, out, _ = self._run([*self.base, "show", "Roof plan", "--format", "md"])
        self.assertEqual(code, 0)
        self.assertIn("# Roof plan", out)

        code, out, _ = self._run([*self.base, "show", "Roof plan", "--format", "srt"])
        self.assertEqual(code, 0)
        self.assertIn("00:00:00,000 --> 00:00:00,900", out)

        code, out, _ = self._run([*self.base, "show", "Roof plan", "--format", "vtt", "--start", "5"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("WEBVTT\n\n"))
        self.assertIn("Call the roofer Monday.", out)
        self.assertNotIn("The roof leaks.", out)

        # Doctor healthy & unhealthy
        code, out, _ = self._run([*self.base, "doctor"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["ok"])

        code, out, _ = self._run(["--library", str(Path(self.tmp.name) / "missing"), "--cache", str(self.cache), "doctor"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["ok"])

        exp_dir = Path(self.tmp.name) / "exported"
        code, out, _ = self._run(
            [*self.base, "export", "--out", str(exp_dir), "--format", "srt", "--since", "2026-12-06", "--dry-run"]
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["dry_run"])
        self.assertEqual((payload["format"], payload["written"]), ("srt", 1))

    def test_cli_errors(self):
        code, _, err = self._run([*self.base, "show", "nonexistent"])
        self.assertEqual(code, 1)
        self.assertIn("error:", err)

        # Always pass explicit temporary --cache so tests never touch the user's real cache
        code, _, err = self._run(
            ["--library", str(Path(self.tmp.name) / "missing"), "--cache", str(self.cache), "status"]
        )
        self.assertEqual(code, 1)
        self.assertIn("does not exist", err)

        # Invalid --since date on export, list, and search
        code, _, err = self._run([*self.base, "export", "--out", str(Path(self.tmp.name) / "x"), "--since", "bad-date"])
        self.assertEqual(code, 1)
        self.assertIn("error:", err)

        code, _, err = self._run([*self.base, "list", "--since", "2026/12/01"])
        self.assertEqual(code, 1)
        self.assertIn("YYYY-MM-DD", err)

        # Invalid subtitle show flags & missing transcript on srt/vtt return exit code 1
        code, _, err = self._run([*self.base, "show", "Tap", "--format", "srt"])
        self.assertEqual(code, 1)
        self.assertIn("no transcript", err)

        for bad_args in (
            ["show", "Roof plan", "--format", "srt", "--start", "-1"],
            ["show", "Roof plan", "--format", "vtt", "--end", "-1"],
            ["show", "Roof plan", "--format", "srt", "--start", "10", "--end", "5"],
        ):
            code, _, err = self._run([*self.base, *bad_args])
            self.assertEqual(code, 1)
            self.assertIn("error:", err)

        # Unwritable cache handled cleanly without traceback
        with patch("murmurs.export._ensure_private_dir", side_effect=PermissionError("read-only fs")):
            code, _, err = self._run([*self.base, "status"])
        self.assertEqual(code, 1)
        self.assertIn("read-only fs", err)

    def test_cli_mcp_success_and_missing_extra(self):
        fake_server = MagicMock()
        fake_mod = MagicMock()
        fake_mod.build.return_value = fake_server
        with patch.dict(sys.modules, {"murmurs.mcp_server": fake_mod}):
            code, _, err = self._run([*self.base, "mcp"])
        self.assertEqual((code, err), (0, ""))
        fake_server.run.assert_called_once_with(transport="stdio")

        real_import = builtins.__import__

        def block_mcp(name, *args, **kwargs):
            if name == "mcp" or name.startswith("mcp.") or (name == "" and "mcp_server" in str(args)):
                raise ImportError("No module named 'mcp'")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=block_mcp):
            code, _, err = self._run([*self.base, "mcp"])
        self.assertEqual(code, 1)
        self.assertIn("murmurs[mcp]", err)

    def test_module_entrypoint(self):
        with (
            patch.object(sys, "argv", ["murmurs", "--version"]),
            redirect_stdout(io.StringIO()) as out,
            self.assertRaises(SystemExit) as cm,
        ):
            runpy.run_module("murmurs", run_name="__main__")
        self.assertEqual(cm.exception.code, 0)
        self.assertIn(__version__, out.getvalue())


if __name__ == "__main__":
    unittest.main()
