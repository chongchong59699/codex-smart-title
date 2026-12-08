import importlib.util
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("smart_title_package", ROOT / "scripts" / "package.py")
releases = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(releases)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "source"
        for relative in releases.RELEASE_FILES:
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((ROOT / relative).read_bytes())

    def test_release_contains_only_manifest_and_excludes_private_files(self):
        private_files = [
            "PROJECT_MEMORY.md", "config.json", "hooks.json", ".env", "credentials.json",
            "var/log.jsonl", "var/state/test-chat.json", "var/ENABLED",
            "hooks/__pycache__/cached.pyc", "hooks/private.py", "scripts/local_credentials.py",
            "docs/private-notes.md", ".git/config", ".idea/workspace.xml",
        ]
        for relative in private_files:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("private fixture", encoding="utf-8")
        destination = releases.package(self.root)
        with ZipFile(destination) as archive:
            actual = set(archive.namelist())
            self.assertIsNone(archive.testzip())
        expected = {"codex-smart-title/" + name for name in releases.RELEASE_FILES}
        self.assertEqual(actual, expected)

    def test_existing_archive_is_not_overwritten(self):
        destination = releases.package(self.root)
        original = destination.read_bytes()
        with self.assertRaises(FileExistsError):
            releases.package(self.root)
        self.assertEqual(destination.read_bytes(), original)

    def test_missing_required_file_aborts_before_creating_output(self):
        (self.root / "LICENSE").unlink()
        with self.assertRaises(ValueError):
            releases.package(self.root)
        self.assertFalse((self.root / "dist").exists())

    def test_version_cannot_escape_output_directory(self):
        (self.root / "VERSION").write_text("../outside", encoding="utf-8")
        with self.assertRaises(ValueError):
            releases.package(self.root)
        self.assertFalse((self.root / "dist").exists())


if __name__ == "__main__":
    unittest.main()
