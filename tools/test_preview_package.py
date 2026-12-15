"""Release archive checks against disposable build inputs."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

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
                package(output)
                [archive] = output.glob("*.zip")
                previous = archive.read_bytes()
                missing = Path("web/app.js")
                missing.unlink()
                with self.assertRaises(FileNotFoundError):
                    package(output)
                self.assertEqual(archive.read_bytes(), previous)
                self.assertEqual(set(output.iterdir()), {archive, output / "bidcrease"})
                missing.write_text("new client")
                package(output)
                with zipfile.ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(z.read("web/app.js"), b"new client")
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
