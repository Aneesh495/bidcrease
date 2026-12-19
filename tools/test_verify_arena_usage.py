"""The arena verifier prints usage when the diagnostics directory is missing."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "verify_arena.py"


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=ROOT, capture_output=True, text=True, timeout=60)


class VerifyArenaUsageTests(unittest.TestCase):
    def test_missing_directory_prints_usage(self):
        result = run()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), "usage: verify_arena.py DIAGNOSTICS_DIR")
        self.assertNotIn("list index out of range", result.stderr)

    def test_extra_arguments_print_usage(self):
        result = run("one", "two")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)

    def test_help_exits_successfully(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage:", result.stderr)

    def test_missing_diagnostics_still_fail(self):
        result = run("/nonexistent")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith("FAIL:"), result.stderr)


if __name__ == "__main__":
    unittest.main()
