import importlib.util
import io
import json
import secrets
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "collect_history.py"
SPEC = importlib.util.spec_from_file_location("collect_history", MODULE_PATH)
collect_history = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(collect_history)

SESSION = {"type": "session_meta", "timestamp": "2026-09-01T00:00:00Z", "payload": {"id": "thread-1", "source": "cli"}}
USAGE = {"input_tokens": 20, "cache_write_input_tokens": 4, "output_tokens": 5, "reasoning_output_tokens": 2}


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record) + "\n" for record in records))


def snapshot(timestamp, count=1):
    total = {name: tokens * count for name, tokens in USAGE.items()}
    return {"type": "event_msg", "timestamp": timestamp, "payload": {
        "type": "token_count", "info": {"total_token_usage": total, "last_token_usage": USAGE},
    }}


def response(timestamp):
    return {"type": "token_usage_record", "timestamp": timestamp, "payload": {"response_id": "resp-1", "usage": USAGE}}


class CollectHistoryTests(unittest.TestCase):
    def test_redact_masks_uri_passwords_and_preserves_usernames(self):
        self.assertEqual("mongodb+srv://audit:[REDACTED]@db/history",
                         collect_history.redact(f"mongodb+srv://audit:{secrets.token_hex(8)}@db/history"))
        self.assertEqual("postgres://audit@db/history", collect_history.redact("postgres://audit@db/history"))

    def test_claude_preserves_distinct_blocks_but_counts_message_usage_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            message = {"role": "assistant", "id": "msg-1", "model": "claude-test"}
            events = [
                {"type": "assistant", "timestamp": timestamp,
                 "message": {**message, "content": [{"type": "text", "text": text}]}}
                for timestamp, text in (("2026-08-01T00:00:00Z", "First block"), ("2026-08-01T00:00:01Z", "Second block"))
            ]
            events[-1]["message"]["usage"] = {"input_tokens": 10}
            for name in ("session-a.jsonl", "session-b.jsonl"):
                write_jsonl(root / "projects" / name, events)

            records = collect_history.collect_claude(root, "test-machine")
            messages = [row for row in records if row["record_type"] == "message"]
            usage = [row for row in records if row["record_type"] == "usage"]
            self.assertEqual(["First block", "Second block"], [row["text"] for row in messages])
            self.assertEqual("claude-test", messages[0]["model"])
            self.assertEqual([("msg-1", 10)], [(row["message_id"], row["usage"]["input_tokens"]) for row in usage])

    def test_claude_retains_uuid_and_marks_cli_provenance_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            event = {
                "type": "user",
                "uuid": "event-1",
                "sessionId": "session-1",
                "entrypoint": "cli",
                "userType": "external",
                "isSidechain": False,
                "timestamp": "2026-09-01T00:00:00Z",
                "message": {"role": "user", "content": "Review this change"},
            }
            notice = {**event, "uuid": "event-2", "sourceToolAssistantUUID": "assistant-event"}
            for name in ("session-a.jsonl", "session-b.jsonl"):
                write_jsonl(root / "projects" / name, [event, notice])

            records = collect_history.collect_claude(root, "test-machine")

            self.assertEqual(2, len(records))
            self.assertFalse(records[0]["injected"])
            self.assertTrue(records[1]["injected"])
            self.assertEqual("event-1", records[0]["event_id"])
            self.assertEqual("session-1", records[0]["session_id"])
            self.assertEqual("unknown", records[0]["delegation_status"])

    def test_legacy_usage_counts_only_changes_in_cumulative_totals(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = [
                {"type": "turn_context", "payload": {"model": "gpt-test"}},
                snapshot("2026-09-01T00:00:01Z"),
                snapshot("2026-09-01T00:00:02Z"),
                snapshot("2026-09-01T00:00:03Z", count=2),
            ]
            write_jsonl(root / "sessions/session.jsonl", events)
            records = collect_history.collect_codex(root, "test-machine")
            self.assertEqual(2, len(records))
            self.assertEqual("gpt-test", records[0]["model"])
            self.assertEqual(2, records[0]["usage"]["reasoning_output_tokens"])

    def test_codex_uses_content_metadata_and_deduplicates_message_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def message(kind):
                return {
                    "type": "response_item", "timestamp": "2026-09-01T00:00:00Z",
                    "payload": {
                        "type": "message", "id": kind, "role": "user",
                        "content": [{"type": "input_text", "text": "Audit my history"}],
                        "internal_chat_message_metadata_passthrough": {"content_item_kinds": [kind]},
                    },
                }

            wrapper = {"type": "response_item", "timestamp": "2026-09-01T00:00:01Z", "payload": {
                "type": "message", "role": "user",
                "content": [{"type": "input_text", "text": "<recommended_plugins>injected</recommended_plugins>"}],
            }}
            for name in ("session-a.jsonl", "session-b.jsonl"):
                write_jsonl(root / "sessions" / name, [message("agents_md.instructions"), message("user.text"), wrapper])

            records = collect_history.collect_codex(root, "test-machine")

            self.assertEqual(3, len(records))
            by_id = {record["event_id"]: record for record in records}
            self.assertTrue(by_id["agents_md.instructions"]["injected"])
            self.assertTrue(by_id[None]["injected"])
            self.assertFalse(by_id["user.text"]["injected"])

    def test_response_usage_replaces_mirrors_across_session_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = snapshot("2026-09-01T00:00:01Z")
            reply = response("2026-09-01T00:00:02Z")
            write_jsonl(root / "sessions/legacy.jsonl", [SESSION, legacy])
            write_jsonl(root / "sessions/complete.jsonl", [SESSION, legacy, reply])
            write_jsonl(root / "sessions/resumed.jsonl", [SESSION, reply])

            records = collect_history.collect_codex(root, "test-machine")
            self.assertEqual(1, len(records))
            self.assertEqual("token_usage_record", records[0]["usage_source"])
            self.assertEqual("resp-1", records[0]["response_id"])
            self.assertEqual(4, records[0]["usage"]["cache_write_input_tokens"])

    def test_main_reconciles_each_response_once_and_preserves_earlier_equal_usage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reply = response("2026-09-02T00:00:00Z")
            # Only the last count mirrors the response, even when two are within the matching window.
            write_jsonl(root / "sessions/session.jsonl", [
                SESSION, snapshot("2026-09-01T12:00:00Z"),
                snapshot("2026-09-01T23:59:50Z", count=2), reply, reply,
                snapshot("2026-09-02T00:00:01Z", count=3),
            ])
            args = ["collect_history.py", "--agent", "codex", "--codex-root", str(root), "--no-local-summary"]
            output = io.StringIO()
            with patch.object(sys, "argv", args), redirect_stdout(output):
                self.assertEqual(0, collect_history.main())

            records = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertCountEqual(
                [("2026-09-01T12:00:00Z", "token_count"), ("2026-09-01T23:59:50Z", "token_count"),
                 ("2026-09-02T00:00:00Z", "token_usage_record")],
                [(row["timestamp"], row["usage_source"]) for row in records],
            )

    def test_reconciliation_removes_mirror_from_later_synchronized_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = snapshot("2026-09-01T00:00:02Z")
            write_jsonl(root / "local/sessions/session.jsonl", [SESSION, response("2026-09-01T00:00:01Z"), legacy])
            write_jsonl(root / "remote/sessions/session.jsonl", [SESSION, legacy])

            records = collect_history.collect_codex(root / "local", "local")
            records.extend(collect_history.collect_codex(root / "remote", "remote"))
            records = collect_history.reconcile_codex_usage(collect_history.deduplicate_usage_records(records))
            self.assertEqual(["token_usage_record"], [record["usage_source"] for record in records])

    def test_codex_groups_nested_delegates_under_root_thread(self):
        records = [
            {"agent": "codex", "thread_id": "root", "parent_thread_id": None},
            {"agent": "codex", "thread_id": "child", "parent_thread_id": "root"},
            {"agent": "codex", "thread_id": "grandchild", "parent_thread_id": "child"},
        ]

        collect_history.mark_codex_thread_roots(records)

        self.assertEqual(["root", "root", "root"], [record["root_thread_id"] for record in records])

    def test_message_deduplication_prefers_direct_occurrence_in_any_order(self):
        direct = {
            "agent": "codex",
            "record_type": "message",
            "event_id": "event-1",
            "delegation_status": "direct",
            "session": "parent.jsonl",
        }
        delegated = {
            "agent": "codex",
            "record_type": "message",
            "event_id": "event-1",
            "delegation_status": "delegated",
            "session": "child.jsonl",
        }

        for records in ([delegated, direct], [direct, delegated]):
            with self.subTest(order=[record["session"] for record in records]):
                deduplicated = collect_history.deduplicate_message_records(records)
                self.assertEqual(1, len(deduplicated))
                self.assertEqual("parent.jsonl", deduplicated[0]["session"])

    def test_time_range_is_start_inclusive_and_end_exclusive(self):
        records = [
            {"timestamp": "2026-09-04T18:29:59Z"},
            {"timestamp": "2026-09-04T18:30:00Z"},
            {"timestamp": "2026-09-11T18:30:00Z"},
        ]

        filtered = collect_history.filter_time_range(
            records,
            datetime(2026, 9, 4, 18, 30, tzinfo=timezone.utc),
            datetime(2026, 9, 11, 18, 30, tzinfo=timezone.utc),
        )

        self.assertEqual([records[1]], filtered)

    def test_no_local_skips_local_collection(self):
        args = ["collect_history.py", "--no-local", "--no-local-summary"]
        with patch.object(sys, "argv", args), patch.object(collect_history, "collect_local") as collect_local:
            self.assertEqual(0, collect_history.main())
            collect_local.assert_not_called()


if __name__ == "__main__":
    unittest.main()
