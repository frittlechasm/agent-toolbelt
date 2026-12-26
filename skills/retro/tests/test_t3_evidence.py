import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import t3_evidence as t3


START = t3.utc("2026-12-01T00:00:00+05:30")
END = t3.utc("2027-01-01T00:00:00+05:30")
STAMP = "2026-12-12T05:00:00.000Z"


def prompt(**extra):
    return {"machine": "local", "agent": "codex", "thread_id": "session", "role": "user",
            "message_origin": "direct", "text": "fixture prompt", "timestamp": STAMP, **extra}


def delivery(**extra):
    return {"driver": "codex", "session": "session", "created_at": STAMP, "thread_id": "app",
            "run_id": "run", "sender_thread_id": None, "created_by": "agent", "creation_source": "mcp",
            "scheduled_task_id": None, "digest": t3.digest("fixture prompt"), **extra}


class EvidenceTests(unittest.TestCase):
    def test_unique_match_requires_host_session_content_and_time(self):
        rows = [prompt(), prompt(machine="other"), prompt(thread_id="other"), prompt(text="other"),
                prompt(timestamp="2026-12-12T06:00:00Z"), prompt(injected=True)]
        data = {"local": {"messages": [delivery(sender_thread_id="origin")]}}
        t3.supplement(rows, data)
        self.assertEqual(rows[0]["message_origin"], "relay")
        self.assertEqual(rows[0]["t3"]["sender_thread_id"], "origin")
        self.assertTrue(all("t3" not in row for row in rows[1:]))
        self.assertEqual(data["local"]["messages"]["unmatched"], 3)
        self.assertNotIn("digest", json.dumps(data))

    def test_duplicate_evidence_is_not_attributed(self):
        for n, m in ((1, 2), (2, 1)):
            rows = [prompt() for _ in range(n)]
            self.assertEqual(t3.attach_origins(rows, [delivery() for _ in range(m)])["ambiguous"], n)
            self.assertTrue(all("t3" not in row for row in rows))

    def test_scheduled_origin_precedes_channel_and_preserves_unknown_human_provenance(self):
        row = prompt(agent="claude", session_id="session")
        t3.attach_origins([row], [delivery(driver="claudeAgent", scheduled_task_id="task")])
        self.assertEqual(row["message_origin"], "scheduled")
        row = prompt(message_origin="unknown")
        t3.attach_origins([row], [delivery(creation_source="server", created_by="user")])
        self.assertEqual(row["message_origin"], "unknown")

    def test_window_excludes_partial_days_and_reasoning_is_not_counted_twice(self):
        first, last = t3.full_days(START, END)
        self.assertEqual((str(first), str(last)), ("2026-12-01", "2026-12-30"))
        data = {"timeZone": "UTC", "sinceDay": str(first), "untilDay": str(last),
                "sources": [{"fingerprint": {"provider": "codex", "resolvedHomePath": "private"}, "status": "ok"}],
                "buckets": [{"provider": "codex", "day": str(first), "totals": {
                    "cachedInputTokens": 30, "uncachedInputTokens": 7, "cacheCreationTokens": 3,
                    "outputTokens": 5, "reasoningTokens": 4}}]}
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(data))):
            report = t3.cli_usage(first, last)
        row = {"agent": "codex", "timestamp": STAMP, "record_type": "usage", "usage": {
            "input_tokens": 40, "cached_input_tokens": 30, "cache_write_input_tokens": 3,
            "output_tokens": 5, "reasoning_output_tokens": 4}}
        t3.reconcile([row, dict(row, timestamp="2026-12-31T03:00:00Z")], report)
        self.assertEqual(report["comparison"]["codex"]["cli_minus_selected"], 0)
        self.assertIsNone(report["comparison"]["claude"]["cli"])
        self.assertNotIn("private", json.dumps(report))
        report["sources"]["codex"] = ["partial"]
        t3.reconcile([row], report)
        self.assertIsNone(report["comparison"]["codex"]["cli_minus_selected"])

    def test_claude_cache_and_access_are_provider_specific(self):
        report = {"status": "ok", "since_utc": "2026-12-01", "until_utc_inclusive": "2026-12-30",
                  "sources": {"claude": ["ok"]}, "tokens": {"claude": 49},
                  "pending_access": {"codex": 1}, "filtered": False}
        rows = [{"agent": "claude", "timestamp": STAMP, "record_type": "usage", "usage": {
            "input_tokens": 8, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 30, "output_tokens": 2}}]
        t3.reconcile(rows, report)
        self.assertEqual(report["comparison"]["claude"]["cli_minus_selected"], -1)
        report["pending_access"]["claudeAgent"] = 1
        t3.reconcile(rows, report)
        self.assertIsNone(report["comparison"]["claude"]["cli_minus_selected"])

    def test_retained_runs_and_partial_collection(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, T3CODE_HOME=tmp):
            path = Path(tmp) / "userdata/statev2.sqlite"
            path.parent.mkdir()
            conn = sqlite3.connect(path)
            conn.executescript("""
              CREATE TABLE workflow_runs(workflow, run_id, started_at, status, pauses, detail);
              CREATE TABLE workflow_steps(run_id, kind, status, attempts);
              INSERT INTO workflow_steps VALUES ('2','agent','failed',2),('2','code','completed',1);
            """)
            for i, state in enumerate(("skipped", "paused", "stopped", "completed")):
                conn.execute("INSERT INTO workflow_runs VALUES ('job',?,?,?,0,'private')",
                             (str(i), STAMP if i < 3 else t3.iso(END), state))
            conn.commit()
            conn.close()
            with patch.object(t3, "cli_usage", side_effect=subprocess.TimeoutExpired("private", 1)):
                report = t3.snapshot(START, END, True)
            self.assertEqual(report["workflows"]["counts"]["job"], {"paused": 1, "skipped": 1, "stopped": 1})
            stopped = next(r for r in report["workflows"]["runs"] if r["status"] == "stopped")
            self.assertEqual((stopped["agent_steps"], stopped["retries"]), (1, 1))
            self.assertEqual(report["messages"]["status"], "unavailable")
            self.assertEqual(report["usage"]["status"], "unavailable")
            self.assertNotIn("private", json.dumps(report))

    def test_audit_cli_reports_matched_origins_and_utc_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            sessions = home / ".codex/sessions"
            sessions.mkdir(parents=True)
            events = [
                ("session_meta", {"id": "session", "source": "cli"}),
                ("response_item", {"type": "message", "role": "user", "content": "fixture prompt"}),
                ("token_usage_record", {"response_id": "answer", "usage": {"input_tokens": 15, "output_tokens": 5}}),
            ]
            (sessions / "one.jsonl").write_text("".join(json.dumps({
                "type": kind, "timestamp": STAMP, "payload": payload}) + "\n" for kind, payload in events))
            state = home / ".t3/userdata"
            state.mkdir(parents=True)
            db = sqlite3.connect(state / "statev2.sqlite")
            db.executescript("""
                CREATE TABLE workflow_runs(workflow, run_id, started_at, status, pauses, detail);
                CREATE TABLE workflow_steps(run_id, kind, status, attempts);
                CREATE TABLE orchestration_v2_projection_threads(thread_id);
                CREATE TABLE orchestration_v2_projection_provider_threads(provider_thread_id, driver, payload_json);
                CREATE TABLE orchestration_v2_projection_runs(thread_id, run_id, provider_thread_id);
                CREATE TABLE orchestration_v2_projection_messages(thread_id, run_id, role, created_at, payload_json);
                INSERT INTO orchestration_v2_projection_threads VALUES ('app');
                INSERT INTO orchestration_v2_projection_provider_threads VALUES ('p','codex',
                    '{"nativeThreadRef":{"strength":"strong","nativeId":"session"}}');
                INSERT INTO orchestration_v2_projection_runs VALUES ('app','run','p');
            """)
            db.execute("INSERT INTO orchestration_v2_projection_messages VALUES ('app','run','user',?,?)",
                       (STAMP, json.dumps({"text":"fixture prompt", "scheduledTaskId":"task", "creationSource":"mcp"})))
            db.commit()
            db.close()
            launcher = home / ".local/bin/t3"
            launcher.parent.mkdir(parents=True)
            launcher.write_text("""#!/bin/sh
[ "$*" = "usage tokens --since 2026-12-01 --until 2026-12-30" ] || exit 1
cat <<'END'
{"timeZone":"UTC","sinceDay":"2026-12-01","untilDay":"2026-12-30",
 "sources":[{"fingerprint":{"provider":"codex"},"status":"ok"}],
 "buckets":[{"provider":"codex","day":"2026-12-12","totals":{
 "uncachedInputTokens":15,"cachedInputTokens":2,"cacheCreationTokens":0,"outputTokens":5}}]}
END
""")
            launcher.chmod(0o700)
            cmd = [sys.executable, "-B", SCRIPTS / "audit.py", "run", "--agent", "codex", "--machine", "local",
                   "--exclude-session", "not-this", "--t3-usage", "--since", START.isoformat(), "--until", END.isoformat()]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True,
                                    env={**os.environ, "HOME": tmp, "T3CODE_HOME": str(home / ".t3")})
            folder = Path(json.loads(result.stdout)["workspace"])
            report = json.loads((folder / "summary.json").read_text())
            self.assertEqual(report["selected_user_message_origins"], {"scheduled": 1})
            info = report["t3"]["local"]
            self.assertEqual(info["messages"]["matched"], 1)
            self.assertEqual(info["usage"]["comparison"]["codex"]["cli_minus_selected"], 2)
            self.assertNotIn("fixture prompt", json.dumps(report))
            messages = [json.loads(line) for line in (folder / "history.jsonl").read_text().splitlines()]
            self.assertEqual(messages[0]["t3"]["scheduled_task_id"], "task")
