#!/usr/bin/env python3
"""Prepare local test evidence. Only explicitly listed, reviewed files are included."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZipFile, ZIP_DEFLATED


STATUSES = ("PASS", "PARTIAL", "FAIL", "NOT RUN", "BLOCKED", "N/A")
CLIPS = {".mp4", ".webm", ".mov", ".mkv"}
STILLS = {".jpg", ".jpeg", ".png", ".webp"}


def component(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-][\w. -]*", name) or name.endswith((" ", ".")):
        raise ValueError("Use a single case ID or filename without path separators")
    return name


def case_ids(cases):
    ids = [component(case["id"]) for case in cases]
    if not ids or len({name.casefold() for name in ids}) != len(ids):
        raise ValueError("Expected distinct case IDs")
    if {"run.json", "readme.md"} & {name.casefold() for name in ids}:
        raise ValueError("Reserved case ID")
    return ids


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def init(root, ids):
    cases = [dict(id=name, steps="", status="NOT RUN", note="", media="", captures=[]) for name in ids]
    ids = case_ids(cases)
    root.mkdir(parents=True)
    for name in ids:
        (root / name).mkdir()
    write_json(root / "run.json", dict(branch="", build="", database="", date="", cases=cases))
    (root / "README.md").write_text(
        f"# Run {root.name}\n\n## Environment, roles and setup\n\n## Final IDs and earlier attempts\n\n"
        "## Captures, coverage and recording review\n\n## Retries, webhooks and restored settings\n",
        encoding="utf-8",
    )


def source(root, relative):
    path = root / relative
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Expected a nonempty regular file: {relative}")
    return path


def cell(value):
    if not isinstance(value, str):
        raise ValueError("Expected text")
    return " ".join(value.split()).replace("\\", "\\\\").replace("|", "\\|")


def required(value):
    value = cell(value)
    if not value:
        raise ValueError("Missing run details, steps or result note")
    return value


def draft(run):
    cases = run["cases"]
    case_ids(cases)
    meta = [required(run[field]) for field in ("branch", "build", "database", "date")]
    counts = Counter()
    steps = {}
    rows = []
    for case in cases:
        name, status = case["id"], case["status"]
        if status not in STATUSES:
            raise ValueError(f"{name}: expected one of {', '.join(STATUSES)}")
        counts[status] += 1
        note = cell(case["note"]) if status == "PASS" else required(case["note"])
        result = f"{status} {note}".rstrip()
        action = required(case["steps"])
        first = steps.setdefault(action, name)
        if first != name:
            action = f"same as {first}"
        media = case["media"]
        evidence = ""
        if media != "":
            filename = component(media)
            if Path(filename).suffix.lower() not in CLIPS | STILLS:
                raise ValueError(f"{name}: expected a clip or screenshot")
            evidence = f"[{filename}]({quote(name + '/' + filename)})"
        rows.append(f"| {name} | {action} | {result} | {evidence} |")
    totals = {status: counts[status] for status in ("PASS", "PARTIAL", "FAIL")}
    totals["skipped"] = counts["BLOCKED"] + counts["NOT RUN"]
    totals["N/A"] = counts["N/A"]
    header = " · ".join(meta + [f"{key} {n}" for key, n in totals.items()])
    return "\n".join([header, "", "| Case | Steps | Status | Evidence |", "|---|---|---|---|", *rows, ""])


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(root, out):
    run = json.loads(source(root, "run.json").read_text(encoding="utf-8"))
    comment = draft(run)
    if out.exists() or out.is_symlink():
        raise ValueError("Choose a new output directory to preserve existing drafts")
    counts = Counter(clips=0, screenshots=0, captures=0)
    missing = []
    with TemporaryDirectory(dir=out.parent) as tmp:
        bundle = Path(tmp)
        (bundle / "draft.md").write_text(comment, encoding="utf-8")
        with ZipFile(bundle / "captures.zip", "w", ZIP_DEFLATED) as archive:
            archive.write(source(root, "README.md"), "README.md")
            for case in run["cases"]:
                name = case["id"]
                media = case["media"]
                if media:
                    relative = Path(name) / media
                    (bundle / name).mkdir()
                    shutil.copyfile(source(root, relative), bundle / relative)
                    counts["clips" if relative.suffix.lower() in CLIPS else "screenshots"] += 1
                elif case["status"] in ("PASS", "FAIL", "PARTIAL"):
                    missing.append(name)
                files = case["captures"]
                if not isinstance(files, list):
                    raise ValueError(f"{name}: expected a list of capture filenames")
                seen = {media.casefold()}
                for filename in files:
                    relative = Path(name) / component(filename)
                    if filename.casefold() in seen or relative.suffix.lower() in CLIPS:
                        raise ValueError(f"{name}: duplicate file or extra clip")
                    seen.add(filename.casefold())
                    archive.write(source(root, relative), relative)
                    counts["captures"] += 1
        write_json(bundle / "manifest.json", {
            "run": root.name, "cases": [case["id"] for case in run["cases"]],
            "counts": counts, "without_media": missing,
            "sha256": inventory(bundle),
        })
        bundle.rename(out)
    print(json.dumps(dict(folder=str(out), counts=counts, without_media=missing)))


def inventory(root):
    # Hash actual files, never filesystem paths supplied by a manifest.
    found = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Bundle contains a symbolic link")
        if not path.is_dir():
            relative = path.relative_to(root).as_posix()
            found[relative] = checksum(source(root, relative))
    return found


def verify(original, copy):
    if original.samefile(copy):
        raise ValueError("Select a separate delivery copy")
    path = source(original, "manifest.json")
    expected = json.loads(path.read_text(encoding="utf-8"))["sha256"]
    if not expected or not isinstance(expected, dict):
        raise ValueError("Invalid manifest")
    expected["manifest.json"] = checksum(path)
    if inventory(original) != expected:
        raise ValueError("Original bundle changed since packaging")
    if inventory(copy) != expected:
        raise ValueError("Delivery has changed, missing or extra files")
    print(f"Verified {len(expected)} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("init", help="create a fresh run directory and case folders")
    start.add_argument("run", type=Path)
    start.add_argument("cases", nargs="+")
    pack = commands.add_parser("build", help="create a new bundle from reviewed inputs")
    pack.add_argument("run", type=Path)
    pack.add_argument("output", type=Path)
    check = commands.add_parser("verify", help="check a delivery copy against the original manifest")
    check.add_argument("output", type=Path)
    check.add_argument("copy", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command == "init":
            init(args.run, args.cases)
        elif args.command == "build":
            build(args.run, args.output)
        else:
            verify(args.output, args.copy)
    except (KeyError, TypeError, ValueError, OSError) as error:
        sys.exit(f"Evidence: {error}")


if __name__ == "__main__":
    main()
