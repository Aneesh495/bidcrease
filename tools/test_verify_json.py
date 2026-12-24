"""Strict evidence reader regressions."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

from verify import read


class VerifyJsonTests(unittest.TestCase):
    def test_duplicate_and_nonfinite_values_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "evidence.json"
            for content in ('{"x":1,"x":2}', '{"nested":{"x":1,"x":2}}', '{"x":NaN}', '{"x":Infinity}'):
                path.write_text(content)
                with self.subTest(content=content), self.assertRaises(ValueError):
                    read(path)
            path.write_text('{"x":1,"nested":{"x":2}}')
            self.assertEqual(read(path), {"x": 1, "nested": {"x": 2}})

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO")
    def test_nonregular_input_does_not_block(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fifo"
            os.mkfifo(path)
            result = subprocess.run([sys.executable, "-c",
                "from verify import read; from pathlib import Path; import sys\n"
                "try: read(Path(sys.argv[1]))\n"
                "except (ValueError,OSError): sys.exit(0)\n"
                "sys.exit(2)", str(path)], cwd=Path(__file__).parent,
                timeout=2, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
