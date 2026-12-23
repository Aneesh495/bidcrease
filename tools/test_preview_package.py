"""Release archive checks against disposable build inputs."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from unittest.mock import patch

from verify import package


class PreviewPackageTest(unittest.TestCase):
    def test_previous_verified_archive_survives_missing_build_input(self):
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as sandbox:
            try:
                os.chdir(sandbox)
                subprocess.run(["git", "init", "-q"], check=True)
                subprocess.run(["git", "-c", "user.name=Test Fixture",
                                "-c", "user.email=fixture@example.invalid",
                                "commit", "-q", "--allow-empty", "-m", "Fixture"], check=True)
                output = Path("output")
                files = [output / "bidcrease", Path("web/index.html"), Path("web/app.js"),
                         Path("web/styles.css"), Path("web/ground.jpg"), Path("web/icon.svg"),
                         Path("data/catalog.json"), Path("data/diagnostic.json"),
                         Path("data/diagnostic-model.json"), Path("docs/PREVIEW_PACKAGE.md")]
                for path in files:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("fixture for " + path.name)
                files[0].chmod(0o755)
                with patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1720000000"}):
                    package(output)
                    [first] = output.glob("*.zip")
                    original = first.read_bytes()
                    with zipfile.ZipFile(first) as z:
                        self.assertEqual(z.getinfo("bidcrease").date_time, (2024, 7, 3, 9, 46, 40))
                        self.assertEqual(
                            (z.getinfo("bidcrease").external_attr >> 16) & 0o777,
                            files[0].stat().st_mode & 0o777,
                        )
                    for path in files:
                        os.utime(path, (1730000000, 1730000000))
                    package(output)
                    self.assertEqual(first.read_bytes(), original)
                package(output)
                [archive] = output.glob("*.zip")
                previous = archive.read_bytes()
                missing = Path("web/app.js")
                missing.unlink()
                with self.assertRaises(FileNotFoundError):
                    package(output)
                self.assertEqual(archive.read_bytes(), previous)
                self.assertEqual(set(output.iterdir()), {archive, output / "bidcrease"})
                # A successful ZIP CRC is not enough: empty assets and
                # a non-executable binary would produce unusable previews.
                missing.write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "nonempty regular"):
                    package(output)
                self.assertEqual(archive.read_bytes(), previous)
                missing.unlink()
                missing.mkdir()
                with self.assertRaisesRegex(ValueError, "nonempty regular"):
                    package(output)
                self.assertEqual(archive.read_bytes(), previous)
                missing.rmdir()
                missing.symlink_to("index.html")
                with self.assertRaisesRegex(ValueError, "nonempty regular"):
                    package(output)
                self.assertEqual(archive.read_bytes(), previous)
                missing.unlink()
                missing.write_text("new client")
                if os.name != "nt":
                    files[0].chmod(0o644)
                    with self.assertRaisesRegex(ValueError, "executable"):
                        package(output)
                    self.assertEqual(archive.read_bytes(), previous)
                    files[0].chmod(0o755)
                package(output)
                with zipfile.ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(z.read("web/app.js"), b"new client")
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
