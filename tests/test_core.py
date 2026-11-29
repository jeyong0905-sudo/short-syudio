import tempfile
import unittest
from datetime import date
from pathlib import Path

from studio import core


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.projects = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, title="아침 루틴 5가지!", **kw):
        return core.create_project(
            title, projects_dir=self.projects, today=date(2026, 11, 29), **kw
        )

    def test_slugify_keeps_korean(self):
        self.assertEqual(core.slugify("아침 루틴 5가지!"), "아침-루틴-5가지")
        self.assertEqual(core.slugify("!!!"), "untitled")

    def test_create_project_files(self):
        folder = self.make(duration=45)
        self.assertEqual(folder.name, "2026-11-29-아침-루틴-5가지")
        for name in ("meta.json", "script.md", "shotlist.md", "upload.md"):
            self.assertTrue((folder / name).is_file(), name)
        self.assertTrue((folder / "raw").is_dir())
        script = (folder / "script.md").read_text(encoding="utf-8")
        self.assertIn("# 아침 루틴 5가지!", script)
        self.assertIn("45초", script)
        self.assertEqual(core.read_meta(folder)["status"], "idea")

    def test_duplicate_and_bad_platform(self):
        self.make()
        with self.assertRaises(FileExistsError):
            self.make()
        with self.assertRaises(ValueError):
            self.make("다른 제목", platforms=("vimeo",))

    def test_list_and_status(self):
        folder = self.make()
        core.set_status(folder.name, "edit", projects_dir=self.projects)
        [(listed, meta)] = core.list_projects(self.projects)
        self.assertEqual(listed, folder)
        self.assertEqual(meta["status"], "edit")
        with self.assertRaises(ValueError):
            core.set_status(folder.name, "done", projects_dir=self.projects)
        with self.assertRaises(FileNotFoundError):
            core.set_status("없음", "edit", projects_dir=self.projects)


if __name__ == "__main__":
    unittest.main()
