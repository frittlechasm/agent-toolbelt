import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/package.py"


class EvidencePackageTests(unittest.TestCase):
    def command(self, *args, succeeds=True):
        result = subprocess.run([sys.executable, SCRIPT, *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, succeeds, result.stderr)
        return result.stdout

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command("init", "run", "TC 1", "TC-2", "TC-3")
        self.run_dir = self.root / "run"
        self.out = self.root / "bundle"
        self.file = self.run_dir / "run.json"
        self.data = json.loads(self.file.read_text())
        self.data.update(branch="test", build="42", database="Postgres", date="2026-10-26")
        self.first, second, third = self.data["cases"]
        self.first.update(status="PASS", steps="Read | write", media="demo clip.mp4", captures=["api.log"])
        second.update(status="BLOCKED", steps="Read | write", note="No login.")
        third.update(status="PARTIAL", steps="Export", note="No export control.")
        (self.run_dir / "TC 1/demo clip.mp4").write_bytes(b"fixture clip")
        (self.run_dir / "TC 1/api.log").write_text("ok")
        (self.run_dir / "TC 1/unreviewed.log").write_text("exclude")
        self.save()

    def save(self):
        self.file.write_text(json.dumps(self.data))

    def test_only_selected_files_and_new_drafts(self):
        summary = json.loads(self.command("build", "run", "bundle"))
        self.assertEqual(summary["without_media"], ["TC-3"])
        self.assertEqual(summary["counts"], dict(clips=1, screenshots=0, captures=1))
        with ZipFile(self.out / "captures.zip") as archive:
            self.assertEqual(archive.namelist(), ["README.md", "TC 1/api.log"])
        draft = self.out / "draft.md"
        text = draft.read_text()
        self.assertIn("PASS 1 · PARTIAL 1 · FAIL 0 · skipped 1 · N/A 0", text)
        self.assertIn("Read \\| write | PASS | [demo clip.mp4](TC%201/demo%20clip.mp4)", text)
        self.assertIn("same as TC 1 | BLOCKED No login.", text)
        draft.write_text("user verdict")
        self.command("build", "run", "bundle", succeeds=False)
        self.assertEqual(draft.read_text(), "user verdict")

    def test_delivery_checks_content_and_inventory(self):
        self.command("build", "run", "bundle")
        delivered = self.root / "copy"
        shutil.copytree(self.out, delivered)
        self.command("verify", "bundle", "copy")
        draft = self.out / "draft.md"
        original = draft.read_bytes()
        draft.write_text("later edit")
        self.command("verify", "bundle", "copy", succeeds=False)
        draft.write_bytes(original)
        extra = delivered / "unexpected.txt"
        extra.write_text("extra")
        self.command("verify", "bundle", "copy", succeeds=False)
        extra.unlink()
        clip = delivered / "TC 1/demo clip.mp4"
        clip.write_bytes(b"changed clip")
        self.command("verify", "bundle", "copy", succeeds=False)
        clip.unlink()
        self.command("verify", "bundle", "copy", succeeds=False)

    def test_invalid_or_unavailable_inputs_leave_no_package(self):
        (self.run_dir / "TC 1/link.log").symlink_to(self.file)
        for change in (dict(id="../bad"), dict(id="tc-2"), dict(media="missing.png"),
                       dict(captures=["../run.json"]), dict(captures=["link.log"]),
                       dict(status="UNKNOWN"), dict(status="FAIL"), dict(captures=["api.log", "api.log"])):
            with self.subTest(change=change):
                self.data["cases"][0] = self.first | change
                self.save()
                self.command("build", "run", "bundle", succeeds=False)
                self.assertFalse(self.out.exists())

    def test_init_never_replaces_run_or_creates_escaped_case(self):
        original = self.file.read_bytes()
        self.command("init", "run", "new-case", succeeds=False)
        self.assertEqual(original, self.file.read_bytes())
        self.command("init", "next", "../escape", succeeds=False)
        self.assertFalse((self.root / "escape").exists())
        self.assertFalse((self.root / "next").exists())
