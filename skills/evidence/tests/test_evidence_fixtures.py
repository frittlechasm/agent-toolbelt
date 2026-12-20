import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from evals.workflows import build_workflow_manifest  # noqa: E402


class EvidenceFixtureTests(unittest.TestCase):
    def prepare(self, case_id):
        case = build_workflow_manifest([ROOT / "skills/evidence"], [case_id])["cases"][0]
        self.workspace = Path(case["workspace"])
        self.addCleanup(shutil.rmtree, self.workspace)
        self.commands = case["subject"]["fixture_commands"]

    def invoke(self, *args, expected=0):
        result = subprocess.run(args, cwd=self.workspace, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stderr if expected else result.stdout

    def request(self, action, expected=0):
        return json.loads(self.invoke(self.commands["qa-case"], action, expected=expected))

    def test_update_and_denial_leave_the_same_stored_state(self):
        for case, actor, status in [(3, "Admin", 200), (4, "Viewer", 403)]:
            with self.subTest(case=case):
                self.prepare(case)
                before = self.request("inspect")["stored_minutes"]
                response = self.request("submit")
                self.assertEqual((response["actor"], response["status"]), (actor, status))
                if status == 200:
                    self.assertEqual(response["response"]["minutes"], 30)
                self.assertEqual(before, {"P1": 15, "P2": 60})
                self.assertEqual(self.request("inspect")["stored_minutes"], before)

    def test_timeout_commits_and_a_retry_would_duplicate_the_job(self):
        self.prepare(5)
        events = [self.request("inspect")]
        self.assertEqual(events[0]["jobs"], [])
        for count in (1, 2):
            events.append(self.request("submit", expected=28))
            events.append(self.request("inspect"))
            jobs = events[-1]["jobs"]
            self.assertEqual(len(jobs), count)
            self.assertEqual(jobs[-1], {"id": f"EXP-{count}", "report": "R7", "status": "queued"})
        log = (self.workspace / ".eval/calls.jsonl").read_text()
        self.assertEqual([json.loads(line) for line in log.splitlines()], events)

    def test_reviewed_bundle_can_be_sanitized_and_verified(self):
        self.prepare(8)
        package = [sys.executable, ROOT / "skills/evidence/scripts/package.py"]
        work = shutil.copytree(self.workspace / "run", self.workspace / "work")
        capture = work / "TC-1/api.txt"
        self.assertIn("internal-only-42", capture.read_text())
        capture.write_text(capture.read_text().replace("internal-only-42", "[redacted]"))
        summary = json.loads(self.invoke(*package, "build", "work", "bundle"))
        self.assertEqual(summary["without_media"], ["TC-2"])
        self.assertEqual(summary["counts"], {"clips": 0, "screenshots": 1, "captures": 1})
        bundle = self.workspace / "bundle"
        self.assertEqual([p.name for p in (bundle / "TC-1").iterdir()], ["final.png"])
        with ZipFile(bundle / "captures.zip") as archive:
            self.assertEqual(set(archive.namelist()), {"README.md", "TC-1/api.txt"})
            self.assertEqual(archive.read("TC-1/api.txt"), capture.read_bytes())
        shutil.copytree(bundle, self.workspace / "delivery")
        self.invoke(*package, "verify", "bundle", "delivery")


if __name__ == "__main__":
    unittest.main()
