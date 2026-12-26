#!/usr/bin/env python3
"""Collect and summarize a history audit in a private workspace."""

import argparse
from contextlib import redirect_stderr
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import collect_history as collector
import summarize_history as summary
import t3_evidence


CACHE = Path.home() / ".cache/agent-artifacts"
FILES = {"history.jsonl", "collection.log", "summary.json"}


def previous_month(now):
    end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return (end - timedelta(days=1)).replace(day=1).isoformat(), end.isoformat()


def period(args, parser):
    windows = [args.previous_month, args.since or args.until, args.all_time, args.recent_days is not None]
    if sum(bool(window) for window in windows) > 1:
        parser.error("Choose one window: calendar month, explicit bounds, full history or recent days")
    if args.previous_month:
        try:
            args.since, args.until = previous_month(datetime.now(ZoneInfo(args.previous_month)))
        except (ValueError, ZoneInfoNotFoundError):
            parser.error("Unknown timezone")
    for bound in (args.since, args.until):
        if bound is not None:
            try:
                if datetime.fromisoformat(bound.replace("Z", "+00:00")).tzinfo is None:
                    raise ValueError
            except ValueError:
                parser.error("Time bounds require ISO timestamps with a timezone")
    count_only = args.last and args.recent_days is None
    args.recent_only = not (args.since or args.until or args.all_time or count_only)
    if args.recent_days is None:
        args.recent_days = 30
    return collector.bounds(args, parser)


def expected_sources(args):
    agents = ("claude", "codex") if args.agent == "all" else (args.agent,)
    # Remote collectors discover their own live and archived directories.
    expected = {(host, agent, None) for host in args.ssh_host for agent in agents}
    if not args.no_local:
        machine = args.machine or socket.gethostname().split(".")[0]
        if "claude" in agents:
            expected.add((machine, "claude", str(Path(args.claude_root).expanduser() / "projects")))
        if "codex" in agents:
            for root in collector.codex_history_directories(Path(args.codex_root).expanduser()):
                expected.add((machine, "codex", str(root)))
    return expected


def cleanup(folder):
    if folder.is_symlink() or folder.resolve().parent != CACHE.resolve() or not folder.name.startswith("retro-"):
        raise ValueError("Expected a retro workspace under the artifact cache")
    if {p.name for p in folder.iterdir()} != FILES or (folder / "summary.json").is_symlink():
        raise ValueError("Unexpected workspace files. Leave this directory intact")
    if json.loads((folder / "summary.json").read_text()).get("workspace") != str(folder.resolve()):
        raise ValueError("Workspace does not match this audit")
    for name in FILES:
        (folder / name).unlink()
    folder.rmdir()


def run(args, parser):
    since, until = period(args, parser)
    if any(not name.strip() for name in args.exclude_session):
        parser.error("Supply the active thread ID")
    if args.no_local and not args.ssh_host:
        parser.error("--no-local needs an SSH host")
    args.ssh_host = list(dict.fromkeys(args.ssh_host))
    hosts = {}
    if args.t3 or args.t3_usage:
        if not since or not until:
            parser.error("T3 evidence requires --previous-month or both --since and --until")
        local = args.machine or socket.gethostname().split(".")[0]
        if not args.no_local and local in args.ssh_host:
            parser.error("T3 evidence requires distinct machine labels")
        if not args.no_local:
            hosts[local] = t3_evidence.snapshot(since, until, args.t3_usage)
        for host in args.ssh_host:
            hosts[host] = t3_evidence.remote(host, since, until, args.t3_usage)
    expected = expected_sources(args)
    log = io.StringIO()
    with redirect_stderr(log):
        records, failures = collector.collect(args, since, until)
        collector.report_collection(records, failures)

    CACHE.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=CACHE, prefix="retro-")).resolve()
    try:
        diagnostics = log.getvalue()
        (folder / "collection.log").write_text(diagnostics)
        with (folder / "history.jsonl").open("w") as evidence:
            result = summary.summarize(records, include=args.include_session, exclude=args.exclude_session,
                                       last=args.last, diagnostics=diagnostics, evidence=evidence, t3=hosts)
        coverage = result["coverage"]
        for root in coverage["roots"]:
            pair = root["machine"], root["agent"]
            expected.discard((*pair, root["root"]))
            expected.discard((*pair, None))
        if expected:
            coverage.update(status="partial", missing_sources=sorted(expected))
        gaps = []
        for host, data in hosts.items():
            if data.get("status") == "unavailable":
                gaps.append(host)
                continue
            for part, details in data.items():
                if details.get("status") == "unavailable":
                    gaps.append(f"{host}/{part}")
        if gaps:
            coverage.update(status="partial", t3_unavailable=gaps)
        result.update(workspace=str(folder), collected_records=len(records))
        (folder / "summary.json").write_text(json.dumps(result, ensure_ascii=False))
    except BaseException:
        for name in FILES:
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()
        raise
    print(json.dumps({"workspace": str(folder), "coverage": coverage["status"], "selection": result["selection"],
                      "invalid_usage_fields": result["invalid_usage_fields"]}))
    return int(coverage["status"] != "complete_for_reported_roots" or bool(result["invalid_usage_fields"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    clean = modes.add_parser("cleanup", help="remove only the files of a completed audit")
    clean.add_argument("folder", type=Path)
    start = modes.add_parser("run", help="collect and select normalized evidence")
    collector.add_collection_arguments(start)
    start.set_defaults(recent_days=None)
    start.add_argument("--previous-month", metavar="TIMEZONE")
    start.add_argument("--t3", action="store_true", help="include T3 message origins and retained workflow runs")
    start.add_argument("--t3-usage", action="store_true", help="include --t3 and reconcile complete UTC days via t3 usage tokens")
    start.add_argument("--all-time", action="store_true")
    start.add_argument("--last", type=summary.positive, help="last N tasks, across all history unless a window is set")
    start.add_argument("--include-session", action="append", default=[])
    start.add_argument("--exclude-session", action="append", required=True, help="active thread ID, repeat for other exclusions")
    args = parser.parse_args()
    try:
        if args.mode == "cleanup":
            cleanup(args.folder)
            return 0
        return run(args, start)
    except (ValueError, OSError) as error:
        print(collector.redact(str(error)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
