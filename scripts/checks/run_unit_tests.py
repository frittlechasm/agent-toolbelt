"""Discover and run nested Python unit tests."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


DEFAULT_JOBS = 4
TEST_PATTERN = "test_*.py"
SUITES = ("full", "fast", "evals")


def run_interactive(command: list[str]) -> int:
    # The terminal sends Ctrl-C to both processes. Let pdb handle it in the worker.
    with subprocess.Popen(command) as worker:
        while True:
            try:
                status = worker.wait()
                break
            except KeyboardInterrupt:
                continue
    if status in (-signal.SIGINT, 128 + signal.SIGINT):
        raise KeyboardInterrupt
    return status


def run_directory(directory: Path, *, live: bool = False) -> tuple[bool, int, str]:
    """Start a fresh interpreter so duplicate module names and global state cannot collide."""
    with tempfile.TemporaryDirectory() as tmp:
        count_file = Path(tmp) / "count"
        command = [sys.executable, __file__, str(directory), str(count_file)]
        try:
            if live and os.name == "posix" and sys.stdin and sys.stdin.isatty():
                status = run_interactive(command)
                output = ""
            else:
                process = subprocess.run(
                    command,
                    stdout=None if live else subprocess.PIPE,
                    stderr=None if live else subprocess.STDOUT,
                    text=True, errors="replace",
                )
                status = process.returncode
                output = process.stdout or ""
        except OSError as error:
            return False, 0, f"ERROR could not start test worker: {error}\n"

        # Exit status alone misses an early exit(0) during discovery or a test.
        try:
            count = int(count_file.read_text())
        except FileNotFoundError:
            return False, 0, output + f"\nERROR worker exited without results (exit {status})\n"
        except (OSError, ValueError):
            return False, 0, output + f"\nERROR invalid worker result (exit {status})\n"
        if not count:
            return False, 0, output + "ERROR no unit tests found in directory\n"
        return status == 0, count, output


def run_unit_tests(repo_root: Path, suite_name: str = "full", *, jobs: int = DEFAULT_JOBS) -> tuple[bool, int, int]:
    """Discover and run nested unittest suites.

    Tests in an evals/tests directory check eval simulators. "evals" runs only those, "fast" runs the rest.
    """
    test_directories = sorted(
        {path.parent for path in repo_root.rglob(TEST_PATTERN)},
        key=lambda path: str(path.relative_to(repo_root)),
    )
    if suite_name != "full":
        test_directories = [
            path for path in test_directories
            if (path.parts[-2:] == ("evals", "tests")) == (suite_name == "evals")
        ]
    if not test_directories:
        print("ERROR no unit tests found")
        return False, 0, 0

    failures = []
    total = 0

    def record(directory: Path, result: tuple[bool, int, str]) -> None:
        nonlocal total
        ok, count, output = result
        if output:
            print(output, end="", flush=True)
        total += count
        if not ok:
            failures.append(str(directory.relative_to(repo_root)))

    if jobs == 1:
        # Inherit the terminal so a test name or debugger prompt is visible immediately.
        for directory in test_directories:
            print(f"==> {directory.relative_to(repo_root)}", flush=True)
            record(directory, run_directory(directory, live=True))
    else:
        # Start the long-running repository tests early, but retain directory order in the report.
        order = sorted(test_directories, key=lambda path: path != repo_root / "tests")
        pool = ThreadPoolExecutor(max_workers=jobs)
        try:
            futures = {path: pool.submit(run_directory, path) for path in order}
            for directory in test_directories:
                print(f"==> {directory.relative_to(repo_root)}")
                record(directory, futures[directory].result())
        finally:
            # The executor's default shutdown would start queued tests after Ctrl-C.
            pool.shutdown(cancel_futures=True)

    if failures:
        print(f"ERROR unit tests failed in: {', '.join(failures)}")
    return not failures, total, len(test_directories)


if __name__ == "__main__":
    directory, count_file = sys.argv[1:]
    tests = unittest.TestLoader().discover(directory, pattern=TEST_PATTERN, top_level_dir=directory)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(tests)
    Path(count_file).write_text(str(result.testsRun))
    raise SystemExit(0 if result.wasSuccessful() else 1)
