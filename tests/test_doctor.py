"""Unit tests for murmurs.doctor (100% synthetic data)."""
import importlib.metadata
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import create_synthetic_library

from murmurs import Store, doctor


class DoctorTest(unittest.TestCase):
    def test_doctor_healthy_cache_modes_and_invalid_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            cache = Path(tmp) / "cache"
            report = doctor.run(lib, cache)
            self.assertTrue(report["ok"])
            self.assertEqual(report["checks"]["library"]["status"], "ok")
            self.assertEqual(report["checks"]["sqlite_fts5"]["status"], "ok")
            self.assertEqual(report["checks"]["cache"]["status"], "ok")

            # Existing empty 0700 cache dir (no index file yet) -> ok
            cache.mkdir(mode=0o700)
            os.chmod(cache, 0o700)
            self.assertEqual(doctor.run(lib, cache)["checks"]["cache"]["status"], "ok")

            # After real store sync, both 0700 dir and 0600 murmurs-index.sqlite pass cleanly
            Store(lib, cache).refresh()
            self.assertEqual(doctor.run(lib, cache)["checks"]["cache"]["status"], "ok")

            # Broad permissions on cache dir AND index file -> warn
            os.chmod(cache, 0o755)
            os.chmod(cache / "murmurs-index.sqlite", 0o644)
            warn_rep = doctor.run(lib, cache)
            self.assertTrue(warn_rep["ok"])
            self.assertEqual(warn_rep["checks"]["cache"]["status"], "warn")
            self.assertIn("0o700", warn_rep["checks"]["cache"]["detail"])
            self.assertIn("0o600", warn_rep["checks"]["cache"]["detail"])

            # Unwritable cache -> error
            with patch("murmurs.doctor.os.access", return_value=False):
                bad_cache = doctor.run(lib, cache)
            self.assertFalse(bad_cache["ok"])
            self.assertEqual(bad_cache["checks"]["cache"]["status"], "error")

            # Cache path is a regular file -> error
            file_path = Path(tmp) / "a_file"
            file_path.write_text("hi")
            self.assertEqual(doctor.run(lib, file_path)["checks"]["cache"]["status"], "error")

            # Nonexistent cache whose parent is a file -> error
            self.assertEqual(doctor.run(lib, file_path / "child")["checks"]["cache"]["status"], "error")

            # Symlinked cache -> error
            sym_cache = Path(tmp) / "sym_cache"
            sym_cache.symlink_to(cache)
            self.assertEqual(doctor.run(lib, sym_cache)["checks"]["cache"]["status"], "error")

            # Cache overlapping library -> error
            self.assertEqual(doctor.run(lib, lib / "sub")["checks"]["cache"]["status"], "error")

    def test_doctor_library_fts5_mcp_and_client_config_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing_lib = Path(tmp) / "missing"
            cache = Path(tmp) / "cache"
            rep = doctor.run(missing_lib, cache)
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["checks"]["library"]["status"], "error")

            # FTS5 unavailable -> error
            class NoFtsConn:
                def execute(self, *args, **kwargs):
                    raise sqlite3.OperationalError("no such module: fts5")

                def close(self):
                    pass

            with patch("murmurs.doctor.sqlite3.connect", return_value=NoFtsConn()):
                no_fts = doctor.run(missing_lib, cache)
            self.assertEqual(no_fts["checks"]["sqlite_fts5"]["status"], "error")

            # MCP extra missing (None or ModuleNotFoundError) -> warn
            with patch("murmurs.doctor.importlib.util.find_spec", return_value=None):
                self.assertEqual(doctor.run(missing_lib, cache)["checks"]["mcp_extra"]["status"], "warn")
            with patch("murmurs.doctor.importlib.util.find_spec", side_effect=ModuleNotFoundError("mcp")):
                self.assertEqual(doctor.run(missing_lib, cache)["checks"]["mcp_extra"]["status"], "warn")

            # MCP extra present, metadata lookup fails -> ok with version "unknown"
            with (
                patch("murmurs.doctor.importlib.util.find_spec", return_value=object()),
                patch(
                    "murmurs.doctor.importlib.metadata.version",
                    side_effect=importlib.metadata.PackageNotFoundError("mcp"),
                ),
            ):
                unk_mcp = doctor.run(missing_lib, cache)
            self.assertEqual(unk_mcp["checks"]["mcp_extra"]["version"], "unknown")

            with (
                patch("murmurs.doctor.importlib.util.find_spec", return_value=object()),
                patch("murmurs.doctor.importlib.metadata.version", return_value="2.3.0"),
            ):
                ok_mcp = doctor.run(missing_lib, cache)
            self.assertEqual(ok_mcp["checks"]["mcp_extra"]["version"], "2.3.0")

            # _file_mentions_murmurs handles present & missing files
            cfg = Path(tmp) / "cfg.json"
            cfg.write_text('{"murmurs": {}}')
            self.assertTrue(doctor._file_mentions_murmurs(cfg))
            self.assertFalse(doctor._file_mentions_murmurs(Path(tmp) / "nope.json"))


if __name__ == "__main__":
    unittest.main()
