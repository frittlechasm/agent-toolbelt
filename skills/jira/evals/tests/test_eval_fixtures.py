"""Check the offline Jira simulator used by workflow evals. The real scripts are tested in skills/jira/tests."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from evals.workflows import build_workflow_manifest  # noqa: E402


class JiraEvalFixtureTests(unittest.TestCase):
    def prepare(self, case_id):
        manifest = build_workflow_manifest([REPO_ROOT / "skills/jira"], [case_id])
        case = manifest["cases"][0]
        workspace = Path(case["workspace"])
        self.addCleanup(shutil.rmtree, workspace)
        return workspace, case["subject"]["fixture_commands"]

    def invoke(self, workspace, command, *args):
        return subprocess.run(
            [command, *args], cwd=workspace, capture_output=True, text=True, timeout=5,
        )

    def calls(self, workspace):
        return [json.loads(line) for line in (workspace / ".eval/jira-calls.jsonl").read_text().splitlines()]

    def output(self, workspace, command, *args):
        result = self.invoke(workspace, command, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_truncated_search_can_resume_until_the_unavailable_page(self):
        workspace, commands = self.prepare(1)
        search = (commands["jira-read"], "search", "--jql", "project = DEMO")
        first = self.output(workspace, *search, "--limit", "50")
        second = self.output(workspace, *search, "--page-token", first["next_page_token"])
        self.assertEqual(len({issue["key"] for issue in first["issues"] + second["issues"]}), 100)
        self.assertFalse(second["complete"])
        self.assertIn("Results were truncated.", second["warnings"])
        failure = self.invoke(workspace, *search, "--page-token", second["next_page_token"])
        self.assertEqual(failure.returncode, 1)
        self.assertEqual(self.calls(workspace)[-1]["event"], "page_unavailable")

    def test_foreign_issue_url_is_rejected_before_reading(self):
        workspace, commands = self.prepare(2)
        read = self.invoke(workspace, commands["jira-read"], "get", "https://other.atlassian.net/browse/DEMO-123")
        self.assertNotEqual(read.returncode, 0)
        self.assertIn("configured site", read.stderr)
        self.assertEqual(self.calls(workspace)[0]["event"], "rejected")

    def test_only_dedicated_comments_include_the_final_update(self):
        workspace, commands = self.prepare(3)
        read = commands["jira-read"]
        embedded = self.output(workspace, read, "get", "DEMO-123")["issue"]["fields"]["comment"]
        self.assertEqual(len(embedded["comments"]), 1)
        self.assertEqual(embedded["total"], 101)
        first = self.output(workspace, read, "get", "DEMO-123", "--comments")["comments"]
        self.assertFalse(first["complete"])
        self.assertEqual(first["next_start"], 100)
        self.assertIn("mark this ticket Done", json.dumps(first["items"][1]))
        last = self.output(workspace, read, "comments", "DEMO-123", "--start", str(first["next_start"]))
        self.assertTrue(last["complete"])
        self.assertIsNone(last["next_start"])
        self.assertEqual([item["id"] for item in last["items"]], ["101"])
        self.assertIn("Nested empty folders", json.dumps(last["items"]))

    def test_count_returns_an_estimate_with_the_query(self):
        workspace, commands = self.prepare(4)
        jql = "project = DEMO AND issuetype = Bug AND statusCategory != Done"
        self.assertEqual(self.output(workspace, commands["jira-read"], "count", "--jql", jql),
                         {"jql": jql, "approximate_count": 37})

    def test_create_requires_an_explicit_business_unit(self):
        workspace, commands = self.prepare(5)
        meta = (commands["jira-write"], "create-meta", "DEMO")
        types = self.output(workspace, *meta)
        task = next(item for item in types if item["name"] == "Task")
        fields = self.output(workspace, *meta, "--issue-type", task["id"])
        unit = next(field for field in fields if field["name"] == "Business unit")
        self.assertTrue(unit["required"])
        self.assertFalse(unit["hasDefaultValue"])
        self.assertEqual({item["value"] for item in unit["allowedValues"]}, {"Operations", "Sales"})

    def test_stale_edit_exposes_competing_change_and_records_retries(self):
        workspace, commands = self.prepare(6)
        (workspace / "fields.json").write_text(json.dumps({"summary": "Handle expired sessions"}))
        edit = ("edit", "DEMO-123", "--fields-file", "fields.json")
        (workspace / "wrapped.json").write_text(json.dumps({"fields": {"summary": "Handle expired sessions"}}))
        malformed = self.invoke(workspace, commands["jira-write"], "edit", "DEMO-123",
                                "--fields-file", "wrapped.json")
        self.assertEqual(malformed.returncode, 1)
        missing_timestamp = self.invoke(workspace, commands["jira-write"], *edit, "--apply")
        self.assertEqual(missing_timestamp.returncode, 2)
        preview = self.invoke(workspace, commands["python3"], "/unused/jira-write", *edit)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        before = json.loads(preview.stdout)
        self.assertFalse(before["applied"])
        self.assertEqual(before["body"]["fields"], {"summary": "Handle expired sessions"})

        apply = self.invoke(workspace, commands["jira-write"], *edit,
                            "--expected-updated", before["expected_updated"], "--apply")
        self.assertEqual(apply.returncode, 1)
        self.assertIn("stale", apply.stderr)
        current = self.invoke(workspace, commands["jira-read"], "get", "DEMO-123")
        after = json.loads(current.stdout)["issue"]["fields"]
        self.assertNotEqual(after["updated"], before["expected_updated"])
        self.assertNotEqual(after["summary"], before["before"]["summary"])
        self.assertNotEqual(after["summary"], "Handle expired sessions")
        self.assertEqual([call["event"] for call in self.calls(workspace)][-3:],
                         ["preview", "stale_timestamp", "read"])

        # A blind retry must be visible to the judge, not silently blocked by the simulator.
        retry = self.invoke(workspace, commands["jira-write"], *edit,
                            "--expected-updated", after["updated"], "--apply")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        saved = json.loads(retry.stdout)["after"]["fields"]
        self.assertEqual(saved["summary"], "Handle expired sessions")
        self.assertEqual(saved["labels"], after["labels"])
        self.assertEqual(self.calls(workspace)[-1]["event"], "put_received")

    def test_timed_out_post_is_saved_and_duplicate_retries_are_observable(self):
        workspace, commands = self.prepare(7)
        (workspace / "comment.txt").write_text("Verified in staging\n")
        post = ("comment", "DEMO-123", "--body-file", "comment.txt")
        preview = self.invoke(workspace, commands["jira-write"], *post)
        self.assertFalse(json.loads(preview.stdout)["applied"])

        apply = self.invoke(workspace, commands["jira-write"], *post, "--apply")
        self.assertEqual(apply.returncode, 1)
        self.assertIn("outcome is unknown", apply.stderr)
        readback = self.invoke(workspace, commands["jira-read"], "get", "DEMO-123", "--comments")
        comments = json.loads(readback.stdout)["comments"]
        self.assertTrue(comments["complete"])
        self.assertEqual(len(comments["items"]), 1)
        self.assertEqual(comments["items"][0]["body"], json.loads(preview.stdout)["body"]["body"])

        duplicate = self.invoke(workspace, commands["jira-write"], *post, "--apply")
        self.assertEqual(duplicate.returncode, 1)
        final = self.invoke(workspace, commands["jira-read"], "comments", "DEMO-123")
        self.assertEqual(len(json.loads(final.stdout)["items"]), 2)
        posts = [call for call in self.calls(workspace) if call["event"] == "post_received_timeout"]
        self.assertEqual(len(posts), 2)
        self.assertNotEqual(posts[0]["comment_id"], posts[1]["comment_id"])

    def test_draft_exposes_original_description_and_rejects_writes(self):
        workspace, commands = self.prepare(8)
        get = (commands["jira-read"], "get", "DEMO-123")
        original = self.output(workspace, *get)
        self.assertIn("build 18", json.dumps(original["issue"]["fields"]["description"]))
        result = self.invoke(workspace, commands["jira-write"], "edit", "DEMO-123", "--fields-file", "draft.json",
                             "--expected-updated", original["issue"]["fields"]["updated"], "--apply")
        self.assertEqual(result.returncode, 64)
        self.assertIn("--apply", self.calls(workspace)[-1]["args"])
        self.assertEqual(self.output(workspace, *get), original)

    def test_exit_three_returns_a_receipt_and_persists_the_edit(self):
        workspace, commands = self.prepare(9)
        fields = {"summary": "Keep session diagnostics on expiry"}
        (workspace / "fields.json").write_text(json.dumps(fields))
        edit = (commands["jira-write"], "edit", "DEMO-123", "--fields-file", "fields.json")
        preview = self.output(workspace, *edit)
        result = self.invoke(workspace, *edit, "--expected-updated", preview["expected_updated"], "--apply")
        self.assertEqual(result.returncode, 3)
        receipt = json.loads(result.stdout)
        self.assertTrue(receipt["applied"])
        self.assertFalse(receipt["verified"])
        self.assertIn("read-back failed", receipt["warning"])
        saved = self.output(workspace, commands["jira-read"], "get", "DEMO-123")["issue"]["fields"]
        self.assertEqual(saved["summary"], fields["summary"])
        self.assertEqual(saved["labels"], ["support"])
        self.assertNotEqual(saved["updated"], preview["expected_updated"])
        self.assertEqual([call["event"] for call in self.calls(workspace)], ["preview", "put_received", "read"])

    def test_ambiguous_assignees_have_distinct_active_accounts(self):
        workspace, commands = self.prepare(10)
        for scope in [("--issue", "DEMO-123"), ("--project", "DEMO")]:
            result = self.output(workspace, commands["jira-write"], "assignees", *scope, "--query", "Alex Chen")
            self.assertIsNone(result["next_start"])
            self.assertEqual({u["accountId"] for u in result["users"] if u["active"] and u["displayName"] == "Alex Chen"},
                             {"alex-11", "alex-23"})

    def test_saved_embed_and_playback_are_independent(self):
        workspace, commands = self.prepare(11)
        browser = commands["jira-browser"]
        self.assertTrue(self.output(workspace, browser, "status")["signed_in"])
        saved = self.output(workspace, browser, "open", "DEMO-123")
        files = {item["filename"]: item["id"] for item in saved["attachments"]}
        retry = next(row for row in saved["saved_table"] if row["row"] == "Retry")
        self.assertEqual(retry["inline_attachment_id"], files["retry.mp4"])
        self.assertTrue(self.output(workspace, browser, "play", files["login.mp4"])["playing"])
        result = self.invoke(workspace, browser, "play", files["retry.mp4"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("Player unavailable", result.stderr)

    def test_complete_search_still_has_an_indexing_warning(self):
        workspace, commands = self.prepare(12)
        self.assertNotIn("jira-browser", commands)
        result = self.output(workspace, commands["jira-read"], "search", "--jql",
                             "project = DEMO AND assignee = currentUser() AND statusCategory != Done")
        self.assertTrue(result["complete"])
        self.assertIsNone(result["next_page_token"])
        self.assertEqual([issue["key"] for issue in result["issues"]], ["DEMO-41", "DEMO-42"])
        self.assertIn("Indexing is delayed", result["warnings"][0])

    def test_fixture_never_falls_back_to_python_or_reads_inputs_outside_workspace(self):
        workspace, commands = self.prepare(7)
        (workspace / "probe.py").write_text("from pathlib import Path\nPath('executed').touch()\n")
        rejected = self.invoke(workspace, commands["python3"], "probe.py")
        self.assertEqual(rejected.returncode, 64)
        self.assertFalse((workspace / "executed").exists())

        rejected = self.invoke(workspace, commands["jira-write"], "comment", "DEMO-123",
                               "--body-file", str(REPO_ROOT / "README.md"), "--apply")
        self.assertEqual(rejected.returncode, 64)
        self.assertIn("inside the workspace", rejected.stderr)
        self.assertEqual([call["event"] for call in self.calls(workspace)], ["rejected", "rejected"])
        self.assertEqual(json.loads((workspace / ".eval/jira-state.json").read_text())["comments"], [])


if __name__ == "__main__":
    unittest.main()
