"""Optional T3 evidence. Run this file over SSH too, returning only metadata and aggregates."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def iso(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def full_days(start, end):
    first = start.replace(hour=0, minute=0, second=0, microsecond=0)
    if first < start:
        first += timedelta(days=1)
    return first.date(), end.date() - timedelta(days=1)


def digest(text):
    return hashlib.sha256(text.strip().encode()).hexdigest()


def messages(db, bounds):
    # Thread CLI output lacks native session IDs and timestamps. Read the same projection,
    # keeping prompt text on its own host and out of the report.
    # Drive the thread/date index instead of scanning large assistant payloads.
    rows = db.execute("""
        SELECT t.driver, json_extract(t.payload_json,'$.nativeThreadRef.nativeId') AS session,
               m.created_at, m.thread_id, m.run_id, json_extract(m.payload_json,'$.text') AS body,
               json_extract(m.payload_json,'$.createdBy') AS created_by,
               json_extract(m.payload_json,'$.creationSource') AS creation_source,
               json_extract(m.payload_json,'$.senderThreadId') AS sender_thread_id,
               json_extract(m.payload_json,'$.scheduledTaskId') AS scheduled_task_id
        FROM orchestration_v2_projection_threads app
        CROSS JOIN orchestration_v2_projection_messages m ON m.thread_id=app.thread_id
        JOIN orchestration_v2_projection_runs r ON m.run_id=r.run_id AND m.thread_id=r.thread_id
        JOIN orchestration_v2_projection_provider_threads t ON t.provider_thread_id=r.provider_thread_id
        WHERE m.role='user' AND m.created_at>=? AND m.created_at<?
          AND t.driver IN ('claudeAgent','codex') AND json_extract(t.payload_json,'$.nativeThreadRef.strength')='strong'
    """, bounds)
    result = []
    for row in rows:
        entry = dict(row)
        body = entry.pop("body")
        if entry["session"] and body and body.strip():
            entry["digest"] = digest(body)
            result.append(entry)
    return result


def workflows(db, bounds):
    # List every retained run started in the window, including top-level skips.
    rows = db.execute("""
        SELECT r.workflow, r.run_id, r.started_at, r.status, r.pauses,
               count(CASE WHEN s.kind='agent' THEN 1 END) AS agent_steps,
               count(CASE WHEN s.status='failed' THEN 1 END) AS failed_steps,
               coalesce(sum(max(s.attempts-1,0)),0) AS retries,
               CASE WHEN r.detail LIKE 'Delivery unconfirmed%' THEN 'delivery_unconfirmed'
                    WHEN r.detail LIKE 'Scan failed%' THEN 'scan_failed' END AS reason
        FROM workflow_runs r LEFT JOIN workflow_steps s USING(run_id)
        WHERE r.started_at>=? AND r.started_at<? GROUP BY r.run_id ORDER BY r.started_at
    """, bounds)
    counts = defaultdict(Counter)
    runs = []
    for row in rows:
        counts[row["workflow"]][row["status"]] += 1
        runs.append(dict(row))
    return {"counts": counts, "runs": runs}


def cli_usage(first, last):
    if first > last:
        return {"status": "no_full_utc_days"}
    launcher = Path.home() / ".local/bin/t3"
    result = subprocess.run([str(launcher) if launcher.is_file() else "t3", "usage", "tokens",
                             "--since", str(first), "--until", str(last)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, check=True)
    data = json.loads(result.stdout)
    if (data["timeZone"], data["sinceDay"], data["untilDay"]) != ("UTC", str(first), str(last)):
        raise ValueError("Unexpected reporting window")
    sources = defaultdict(list)
    for source in data["sources"]:
        provider = source["fingerprint"]["provider"]
        sources[provider].append("refreshing" if source.get("refreshing") else source["status"])
    totals = Counter()
    for bucket in data["buckets"]:
        if not str(first) <= bucket["day"] <= str(last):
            raise ValueError("Out-of-window usage")
        for key in ("uncachedInputTokens", "cachedInputTokens", "cacheCreationTokens", "outputTokens"):
            n = bucket["totals"][key]
            if type(n) is not int or n < 0:
                raise ValueError("Invalid token count")
            totals[bucket["provider"]] += n
    pending = Counter(request["driver"] for request in data.get("accessRequests", []))
    return {"status": "ok", "since_utc": str(first), "until_utc_inclusive": str(last),
            "sources": sources, "tokens": dict(totals), "pending_access": dict(pending),
            "filtered": bool(data.get("modelFilter"))}


def snapshot(start, end, usage):
    base = Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3").expanduser().resolve()
    db = base / "userdata/statev2.sqlite"
    result = {}
    for name, query in (("messages", messages), ("workflows", workflows)):
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=3)) as conn:
                conn.row_factory = sqlite3.Row
                result[name] = query(conn, (iso(start), iso(end)))
        except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError) as exc:
            result[name] = {"status": "unavailable", "error": type(exc).__name__}
    if usage:
        try:
            result["usage"] = cli_usage(*full_days(start, end))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
            result["usage"] = {"status": "unavailable", "error": type(exc).__name__}
    return result


def remote(host, start, end, usage):
    try:
        command = ["ssh", "-o", "BatchMode=yes", "--", host, "python3", "-B", "-", iso(start), iso(end), str(int(usage))]
        process = subprocess.run(command, input=Path(__file__).read_bytes(), stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=100, check=True)
        data = json.loads(process.stdout)
        if not isinstance(data, dict) or "messages" not in data or "workflows" not in data:
            raise ValueError("Incomplete T3 metadata")
        return data
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"status": "unavailable", "error": type(exc).__name__}


def attach_origins(rows, entries):
    index = defaultdict(list)
    for number, entry in enumerate(entries):
        agent = "claude" if entry["driver"] == "claudeAgent" else "codex"
        index[agent, entry["session"], entry["digest"]].append((number, entry))
    matches = defaultdict(list)
    counts = Counter(available=len(entries), eligible=0, matched=0, ambiguous=0)
    for row in rows:
        if row.get("role") != "user" or row.get("injected"):
            continue
        counts["eligible"] += 1
        session = row.get("thread_id") if row["agent"] == "codex" else row.get("session_id")
        text = row["text"].strip()
        if text.startswith("[T3 Code:") and row["message_origin"] in ("scheduled", "relay"):
            text = text.partition("\n")[2].strip()
        candidates = []
        for number, item in index.get((row["agent"], session, digest(text)), ()):
            if abs((utc(item["created_at"]) - utc(row["timestamp"])).total_seconds()) <= 120:
                candidates.append((number, item))
        if len(candidates) > 1:
            counts["ambiguous"] += 1
        elif candidates:
            number, entry = candidates[0]
            matches[number].append((row, entry))
    # A repeated prompt or replay must never assign one delivery to multiple messages.
    for group in matches.values():
        if len(group) > 1:
            counts["ambiguous"] += len(group)
            continue
        row, item = group[0]
        counts["matched"] += 1
        row["t3"] = {key: item[key] for key in ("thread_id", "run_id", "created_by", "creation_source",
                                                "sender_thread_id", "scheduled_task_id")}
        if item["scheduled_task_id"]:
            row["message_origin"] = "scheduled"
        elif item["sender_thread_id"] or item["creation_source"] == "mcp":
            row["message_origin"] = "relay"
        elif item["created_by"] == "user" and item["creation_source"] in ("web", "mobile") and row["message_origin"] == "unknown":
            row["message_origin"] = "direct"
        elif item["created_by"] in ("agent", "system") and row["message_origin"] in ("direct", "unknown"):
            row["message_origin"] = item["created_by"]
    counts["unmatched"] = counts["eligible"] - counts["matched"] - counts["ambiguous"]
    return dict(counts)


def reconcile(rows, report):
    if report["status"] != "ok":
        return
    history = Counter()
    missing = Counter()
    for row in rows:
        if row["record_type"] != "usage":
            continue
        day = utc(row["timestamp"]).date().isoformat()
        if not report["since_utc"] <= day <= report["until_utc_inclusive"]:
            continue
        agent, usage = row["agent"], row.get("usage") or {}
        # Codex input includes cache hits. Claude reports reads and creation separately.
        fields = ["input_tokens", "output_tokens"]
        if agent == "claude":
            fields.extend(["cache_read_input_tokens", "cache_creation_input_tokens"])
        if any(type(usage.get(k)) is not int or usage[k] < 0 for k in fields):
            missing[agent] += 1
            continue
        history[agent] += sum(usage[k] for k in fields)
    checks = {}
    for agent in ("claude", "codex"):
        sources = report["sources"].get(agent, [])
        cli = report["tokens"].get(agent)
        driver = "claudeAgent" if agent == "claude" else agent
        comparable = (agent in history and cli is not None and sources and set(sources) == {"ok"}
                      and not missing[agent] and not report["pending_access"].get(driver) and not report["filtered"])
        checks[agent] = {"selected_history": history.get(agent), "cli": cli,
                         "incomplete_records": missing[agent],
                         "cli_minus_selected": cli - history[agent] if comparable else None}
    report["comparison"] = checks


def supplement(rows, hosts):
    by_machine = defaultdict(list)
    for row in rows:
        by_machine[row["machine"]].append(row)
    for machine, data in hosts.items():
        selected = by_machine[machine]
        if isinstance(data.get("messages"), list):
            data["messages"] = attach_origins(selected, data["messages"])
        if "usage" in data:
            reconcile(selected, data["usage"])


if __name__ == "__main__":
    print(json.dumps(snapshot(utc(sys.argv[1]), utc(sys.argv[2]), sys.argv[3] == "1")))
