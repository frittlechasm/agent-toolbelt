import json
import os
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evals/fixtures/history/history"


class AuditCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts/audit.py", *args],
                                env={**os.environ, "HOME": str(self.home)}, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def test_fixture_scope_and_cleanup(self):
        result = self.cli("run", "--claude-root", FIXTURE / "claude", "--codex-root", FIXTURE / "codex",
                          "--machine", "fixture", "--exclude-session", "session-gamma.jsonl",
                          "--since", "2026-08-01T05:30:00+05:30", "--until", "2026-09-01T05:30:00+05:30")
        folder = Path(json.loads(result.stdout)["workspace"])
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        report = json.loads((folder / "summary.json").read_text())
        self.assertEqual(report["selection"]["selected_tasks"], 2)
        self.assertGreater(report["selection"]["excluded_records"], 0)
        self.assertEqual(len(report["coverage"]["roots"]), 2)
        rows = [json.loads(line) for line in (folder / "history.jsonl").read_text().splitlines()]
        self.assertEqual({row["agent"] for row in rows}, {"claude"})
        self.assertNotIn(rows[0]["text"], result.stdout)
        saved = folder / "user-report.html"
        saved.write_text("keep me")
        self.cli("cleanup", folder, code=1)
        self.assertTrue(saved.exists())
        saved.unlink()
        self.cli("cleanup", folder)
        self.assertFalse(folder.exists())

    def test_count_only_retains_old_tasks_and_missing_root_is_partial(self):
        result = self.cli("run", "--exclude-session", "audit", "--claude-root", FIXTURE / "claude",
                          "--codex-root", self.home / "absent", "--last", "1", code=1)
        info = json.loads(result.stdout)
        self.assertEqual(info["coverage"], "partial")
        self.assertEqual(info["selection"]["selected_tasks"], 1)
        evidence = (Path(info["workspace"]) / "history.jsonl").read_text()
        self.assertIn("session-beta.jsonl", evidence)
        self.assertNotIn("session-alpha.jsonl", evidence)

    def test_previous_month_is_local_and_crosses_years(self):
        with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
            from audit import previous_month
        now = datetime(2027, 1, 1, 0, 15, tzinfo=ZoneInfo("Asia/Kolkata"))
        self.assertEqual(previous_month(now), ("2026-12-01T00:00:00+05:30", "2027-01-01T00:00:00+05:30"))

    def test_missing_remote_coverage(self):
        # No network. A successful remote with no diagnostics still leaves a coverage gap.
        ssh = self.home / "ssh"
        ssh.write_text("#!/bin/sh\ncat >/dev/null\n")
        ssh.chmod(0o700)
        with patch.dict(os.environ, PATH=f"{self.home}{os.pathsep}{os.environ['PATH']}"):
            result = self.cli("run", "--no-local", "--ssh-host", "fixture", "--previous-month", "Asia/Kolkata",
                              "--exclude-session", "audit", code=1)
        folder = Path(json.loads(result.stdout)["workspace"])
        report = json.loads((folder / "summary.json").read_text())
        self.assertEqual(report["coverage"]["missing_sources"], [["fixture", "claude", None], ["fixture", "codex", None]])

    def test_invalid_windows_fail_before_collecting(self):
        for options in [("--since", "2026-08-01"), ("--last", "0"), ("--until", "2026-08-01T00:00:00Z", "--all-time"),
                        ("--since", "2026-08-02T00:00:00Z", "--until", "2026-08-01T00:00:00Z")]:
            with self.subTest(options=options):
                result = self.cli("run", "--exclude-session", "audit", *options, code=2)
                self.assertIn("error:", result.stderr)
        self.assertFalse((self.home / ".cache").exists())
