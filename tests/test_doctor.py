"""Unit tests for murmurs.doctor (100% synthetic data)."""
import importlib.metadata
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import create_synthetic_library

from murmurs import doctor


class DoctorTest(unittest.TestCase):
    def test_doctor_healthy_and_cache_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            cache = Path(tmp) / "cache"
            # Cache not yet created -> ok
            report = doctor.run(lib, cache)
            self.assertTrue(report["ok"])
            self.assertEqual(report["checks"]["library"]["status"], "ok")
            self.assertEqual(report["checks"]["library"]["recordings"], 3)
            self.assertEqual(report["checks"]["cache"]["status"], "ok")

            # Existing cache with 0o700 -> ok
            cache.mkdir(mode=0o700)
            os.chmod(cache, 0o700)
            self.assertEqual(doctor.run(lib, cache)["checks"]["cache"]["status"], "ok")

            # Existing cache with 0o755 -> warn (still ok overall)
            os.chmod(cache, 0o755)
            warn_rep = doctor.run(lib, cache)
            self.assertTrue(warn_rep["ok"])
            self.assertEqual(warn_rep["checks"]["cache"]["status"], "warn")

            # Unwritable cache -> error
            with patch("murmurs.doctor.os.access", return_value=False):
                bad_cache = doctor.run(lib, cache)
            self.assertFalse(bad_cache["ok"])
            self.assertEqual(bad_cache["checks"]["cache"]["status"], "error")

            # Cache overlapping library -> error
            overlap = doctor.run(lib, lib / "sub")
            self.assertFalse(overlap["ok"])
            self.assertEqual(overlap["checks"]["cache"]["status"], "error")

    def test_doctor_library_error_and_mcp_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing_lib = Path(tmp) / "missing"
            cache = Path(tmp) / "cache"
            rep = doctor.run(missing_lib, cache)
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["checks"]["library"]["status"], "error")

            # MCP extra missing -> warn
            with patch("murmurs.doctor.importlib.util.find_spec", return_value=None):
                no_mcp = doctor.run(missing_lib, cache)
            self.assertEqual(no_mcp["checks"]["mcp_extra"]["status"], "warn")

            # MCP extra present but metadata lookup fails -> ok with version "unknown"
            with (
                patch("murmurs.doctor.importlib.util.find_spec", return_value=object()),
                patch(
                    "murmurs.doctor.importlib.metadata.version",
                    side_effect=importlib.metadata.PackageNotFoundError("mcp"),
                ),
            ):
                unk_mcp = doctor.run(missing_lib, cache)
            self.assertEqual(unk_mcp["checks"]["mcp_extra"]["status"], "ok")
            self.assertEqual(unk_mcp["checks"]["mcp_extra"]["version"], "unknown")

            # MCP extra present with real version string -> ok
            with (
                patch("murmurs.doctor.importlib.util.find_spec", return_value=object()),
                patch("murmurs.doctor.importlib.metadata.version", return_value="2.3.0"),
            ):
                ok_mcp = doctor.run(missing_lib, cache)
            self.assertEqual(ok_mcp["checks"]["mcp_extra"]["version"], "2.3.0")


if __name__ == "__main__":
    unittest.main()
