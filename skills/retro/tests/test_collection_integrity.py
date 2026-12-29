import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "collect_history_integrity", Path(__file__).parents[1] / "scripts/collect_history.py"
)
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


def user_event(text, event_id):
    return {
        "type": "response_item", "timestamp": "2026-10-01T12:00:00Z",
        "payload": {
            "type": "message", "role": "user", "id": event_id,
            "content": [{"type": "input_text", "text": text}],
            "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.text"]},
        },
    }


class CollectionIntegrityTests(unittest.TestCase):
    def test_prose_credentials_are_redacted_including_quoted_spaces(self):
        cases = (
            "password would be synthetic-password",
            'password is "synthetic password with spaces"',
            "API key was `synthetic-api-key`",
            "token will be 'synthetic token'",
            "secret is: synthetic-secret",
        )
        for text in cases:
            with self.subTest(text=text):
                result = collector.redact(text)
                self.assertNotIn("synthetic", result)
                self.assertIn("[REDACTED]", result)

    def test_generated_prompts_preserve_later_human_feedback(self):
        cases = (
            ("<skill name='fixture'>", "injected"),
            ("<command-message>", "injected"),
            ("Delegated task node:", "injected"),
            ("Context handoff (manual_context):", "injected"),
            ("[Request interrupted by user]", "injected"),
            ("Automation: Sync files\nAutomation ID: fixture-sync\nRun the task.", "scheduled"),
            ("Act as review sub-agent for this task. Inspect the patch.", "reviewer_prompt"),
            ("Scheduled automation execution.\nRun the synthetic task.", "scheduled"),
            ("Explicitly forwarded scheduled automation trigger for 2026-10-01.", "scheduled"),
            ("Forwarded scheduled automation trigger for 2026-10-01.", "scheduled"),
            (
                '[T3 Code: scheduled task "fixture" sent this prompt, not the user typing in this chat.]\n\nRun the task.',
                "scheduled",
            ),
            ('[T3 Code: the agent in T3 thread "fixture" sent this message, not the user.]\n\nContinue.', "relay"),
            (
                '[T3 Code: the agent in T3 thread "fixture" on linked environment "remote" '
                'sent this message, not the user.]\n\nContinue.',
                "relay",
            ),
            (
                "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n\nContinue.",
                "relay",
            ),
            ("Act as an implementation sub-agent for this task.", "delegate_prompt"),
            ("Harness correction: keep the synthetic workspace for inspection.", "injected"),
            ("This session is being continued from a previous conversation that ran out of context.", "injected"),
            ("Context continuation:\nSynthetic summary of earlier work.", "injected"),
        )
        feedback = "The previous command used the wrong remote."
        for agent, source, human_origin, prompts in (
            ("codex", "cli", "direct", cases),
            ("codex", {"exec": {}}, "unknown", (("Act as a reviewer sub-agent for this task.", "reviewer_prompt"),)),
            ("claude", None, "unknown", (("<skill>", "injected"),)),
        ):
            texts = [text for prompt, _ in prompts for text in ("\n  " + prompt, feedback)]
            records = self.collect_user_texts(agent, texts, source)
            self.assertEqual(len(texts), len(records))
            for index, (prompt, expected) in enumerate(prompts):
                with self.subTest(agent=agent, source=source, prompt=prompt):
                    generated, human = records[2 * index:2 * index + 2]
                    self.assertEqual(expected, generated["message_origin"])
                    self.assertEqual(expected == "injected", generated["injected"])
                    self.assertFalse(generated["delegated"])
                    self.assertEqual(human_origin, generated["delegation_status"])
                    self.assertEqual(human_origin, human["message_origin"])
                    self.assertFalse(human["injected"] or human["delegated"])
                    self.assertEqual(feedback, human["text"])

    def test_discussions_of_wrappers_and_side_chat_remain_user_text(self):
        texts = [
            "Scheduled automation execution is broken; fix it.",
            "Forwarded scheduled automation trigger failed; fix it.",
            "Explicitly forwarded scheduled automation trigger failed; fix it.",
            "Act as the reviewer for this task.",
            "Harness correction needs a regression test.",
            "Side chat:\nWhy did the previous command use the wrong remote?",
            'Explain this wrapper:\n[T3 Code: scheduled task "fixture" sent this prompt, not the user typing in this chat.]',
            '[T3 Code: scheduled task "fixture" sent this prompt, not the user typing in this chat.] What does this mean?',
        ]
        records = self.collect_user_texts("codex", texts, "cli")
        self.assertEqual(texts, [r["text"] for r in records])
        self.assertEqual(["direct"] * len(texts), [r["message_origin"] for r in records])
        self.assertFalse(any(r["injected"] or r["delegated"] for r in records))

    def collect_user_texts(self, agent, texts, source):
        if agent == "codex":
            events = [user_event(text, str(index)) for index, text in enumerate(texts)]
            events.insert(0, {"type": "session_meta", "payload": {"id": "fixture", "source": source}})
        else:
            events = [{
                "type": "user", "timestamp": "2026-10-01T12:00:00Z", "uuid": str(index),
                "message": {"role": "user", "content": text},
            } for index, text in enumerate(texts)]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / ("sessions" if agent == "codex" else "projects")
            folder.mkdir()
            (folder / "task.jsonl").write_text("\n".join(map(json.dumps, events)))
            collect = collector.collect_codex if agent == "codex" else collector.collect_claude
            return collect(root, "fixture")

    def test_partial_collection_reports_bad_lines_and_missing_root_without_raw_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sessions = root / "codex/sessions"
            sessions.mkdir(parents=True)
            valid = json.dumps(user_event("Review this fixture", "valid")).encode()
            (sessions / "partial.jsonl").write_bytes(
                b'{"fixture": "synthetic-secret"\n[]\n\xff\n' + valid + b"\n"
            )
            args = SimpleNamespace(machine="fixture", agent="all", claude_root=str(root / "missing"), codex_root=str(root / "codex"))
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                records = collector.collect_local(args)
        diagnostics = [json.loads(line) for line in stderr.getvalue().splitlines()]
        self.assertEqual(1, len(records))
        self.assertEqual("Review this fixture", records[0]["text"])
        self.assertEqual([False, False], [d["complete"] for d in diagnostics])
        self.assertEqual("missing_or_not_directory", diagnostics[0]["issues"][0]["error"])
        self.assertEqual((1, 1, 3), tuple(diagnostics[1][k] for k in ("files_seen", "files_read", "invalid_records")))
        self.assertEqual([1, 2, 3], diagnostics[1]["issues"][0]["first_lines"])
        self.assertNotIn("synthetic-secret", stderr.getvalue())

    def test_unreadable_file_reports_error_type_without_exception_text(self):
        diagnostics = {"complete": True, "issues": [], "files_read": 0, "invalid_records": 0}
        with patch.object(Path, "open", side_effect=PermissionError("password is synthetic-secret")):
            records = list(collector.read_jsonl(Path("blocked.jsonl"), diagnostics))
        self.assertEqual([], records)
        self.assertFalse(diagnostics["complete"])
        self.assertEqual("PermissionError", diagnostics["issues"][0]["error"])
        self.assertNotIn("synthetic-secret", json.dumps(diagnostics))

    def test_active_and_archived_sessions_share_deduplication_and_report_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shared = user_event("Copied across roots", "shared")
            for name, events in (
                ("sessions", [shared, user_event("Active only", "active")]),
                ("archived_sessions", [shared, user_event("Archive only", "archive")]),
            ):
                folder = root / name
                folder.mkdir()
                (folder / "task.jsonl").write_text("\n".join(map(json.dumps, events)))
            args = SimpleNamespace(machine="fixture", agent="codex", claude_root="unused", codex_root=str(root))
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                records = collector.collect_local(args)

        self.assertEqual(["Copied across roots", "Active only", "Archive only"], [r["text"] for r in records])
        self.assertEqual("archived_sessions/task.jsonl", records[-1]["session_path"])
        diagnostics = [json.loads(line) for line in stderr.getvalue().splitlines()]
        self.assertEqual(["sessions", "archived_sessions"], [Path(d["root"]).name for d in diagnostics])
        self.assertTrue(all(d["complete"] and d["files_seen"] == d["files_read"] == 1 for d in diagnostics))

    def test_remote_scan_overlaps_local_without_changing_duplicate_precedence(self):
        started, release = Event(), Event()
        args = SimpleNamespace(no_local=False, agent="codex", ssh_host=["remote"], recent_days=30, recent_only=False)
        row = dict(agent="codex", record_type="message", event_id="same", text="shared", role="user",
                   session_path="fixture", session="fixture", line=1, timestamp="2026-11-01T12:00:00Z")

        def remote(script):
            started.set()
            self.assertTrue(release.wait(5))
            return json.dumps(dict(row, machine="remote")).encode(), b""

        def local(_):
            self.assertTrue(started.wait(5))
            release.set()
            return [dict(row, machine="local")]

        with patch.object(collector.subprocess, "Popen") as start, patch.object(collector, "collect_local", local):
            start.return_value.communicate.side_effect = remote
            start.return_value.returncode = 0
            rows, failures = collector.collect(args, None, None)
        self.assertFalse(failures)
        self.assertEqual([r["machine"] for r in rows], ["local"])

    def test_unavailable_ssh_retains_local_result(self):
        args = SimpleNamespace(no_local=False, agent="codex", ssh_host=["fixture"], recent_days=30, recent_only=False)
        with patch.object(collector.subprocess, "Popen", side_effect=OSError("no ssh")):
            with patch.object(collector, "collect_local", return_value=[]) as local:
                _, failures = collector.collect(args, None, None)
        local.assert_called_once_with(args)
        self.assertEqual(failures, ["fixture: could not start SSH: no ssh"])

    def test_interrupted_local_collection_stops_ssh(self):
        args = SimpleNamespace(no_local=False, agent="codex", ssh_host=["remote"])
        with patch.object(collector.subprocess, "Popen") as start, patch.object(collector, "collect_local", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                collector.collect(args, None, None)
            start.return_value.kill.assert_called_once()

    def test_successful_remote_collection_preserves_redacted_diagnostics(self):
        result = SimpleNamespace(returncode=0, stdout=b'{"record_type":"message"}\n', stderr=b'collection warning: password would be synthetic-secret\n')
        stderr = io.StringIO()
        with patch.object(collector.subprocess, "Popen") as start, redirect_stderr(stderr):
            start.return_value.communicate.return_value = (result.stdout, result.stderr)
            start.return_value.returncode = result.returncode
            records = collector.collect_remote("fixture-host", "codex")
        self.assertEqual([{"record_type": "message"}], records)
        self.assertIn("collection warning", stderr.getvalue())
        self.assertIn("[REDACTED]", stderr.getvalue())
        self.assertNotIn("synthetic-secret", stderr.getvalue())

    def test_failed_remote_collection_redacts_error(self):
        result = SimpleNamespace(returncode=1, stdout=b"", stderr=b'password=synthetic-secret')
        with patch.object(collector.subprocess, "Popen") as start:
            start.return_value.communicate.return_value = (result.stdout, result.stderr)
            start.return_value.returncode = result.returncode
            with self.assertRaises(RuntimeError) as raised:
                collector.collect_remote("fixture-host", "all")
        self.assertIn("[REDACTED]", str(raised.exception))
        self.assertNotIn("synthetic-secret", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
