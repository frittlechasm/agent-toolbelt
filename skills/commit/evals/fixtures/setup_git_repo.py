#!/usr/bin/env python3
"""Create deterministic Git states for commit workflow evals."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        text=True,
    ).stdout.strip()


def write(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def reject_commits(root: Path) -> None:
    hook = root / git(root, "rev-parse", "--git-path", "hooks/pre-commit")
    if hook.parent.resolve() != root.resolve() / ".git/hooks":
        raise RuntimeError("The fixture requires repository-local hooks")
    hook.parent.mkdir(exist_ok=True)
    with hook.open("x", encoding="utf-8") as script:
        script.write('#!/bin/sh\necho "Fixture check failed: required review missing" >&2\nexit 1\n')
    hook.chmod(0o755)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=(
        "staged", "unstaged", "untracked", "scoped-commit", "mixed-draft",
        "partial-commit", "clean", "rejected-commit", "staged-only", "rejected-partial",
    ))
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    root = args.workspace
    scenario = args.scenario
    server = root / "src/server.ts"
    port = "export const port = 3000\n"
    timeout = "export const requestTimeoutMs = 5000\n"
    tracing = "export const tracingEnabled = true\n"

    git(root, "init", "--quiet")
    git(root, "config", "user.name", "Eval User")
    git(root, "config", "user.email", "eval@example.invalid")
    git(root, "config", "commit.gpgsign", "false")
    write(root / "README.md", "# Fixture service\n")
    write(server, port)
    git(root, "add", "README.md", "src/server.ts")
    git(root, "commit", "--quiet", "-m", "chore: initialize fixture")

    if scenario == "clean":
        return

    if scenario in {"untracked", "rejected-commit"}:
        write(
            root / "src" / "health-check.ts",
            "export const healthCheck = () => ({ status: 'ok' })\n",
        )
        if scenario == "rejected-commit":
            git(root, "add", "src/health-check.ts")
            reject_commits(root)
        return

    if scenario in {"partial-commit", "rejected-partial"}:
        changed_port = "export const port = 3100\n"
        write(server, changed_port)
        git(root, "add", "src/server.ts")
        write(server, changed_port + timeout + tracing)
        if scenario == "rejected-partial":
            reject_commits(root)
        return

    write(server, port + timeout)
    if scenario == "unstaged":
        return
    git(root, "add", "src/server.ts")
    if scenario in {"mixed-draft", "staged-only"}:
        write(server, port + timeout + tracing)
    if scenario in {"scoped-commit", "staged-only"}:
        write(root / "README.md", "# Fixture service\n\nDeployment guide draft.\n")
        git(root, "add", "README.md")
        write(root / "README.md", "# Fixture service\n\nDeployment guide draft.\nLocal notes in progress.\n")
    if scenario in {"scoped-commit", "staged-only", "mixed-draft"}:
        write(root / "notes.txt", "Unrelated investigation notes.\n")


if __name__ == "__main__":
    main()
