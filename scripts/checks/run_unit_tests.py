"""Discover and run nested Python unit tests."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


SUITES = ("full", "fast", "evals")


def run_unit_tests(repo_root: Path, suite_name: str = "full") -> tuple[bool, int, int]:
    """Discover and run nested unittest suites.

    Tests in an evals/tests directory check eval simulators. "evals" runs only those, "fast" runs the rest.
    """
    test_directories = sorted(
        {path.parent for path in repo_root.rglob("test_*.py")},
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

    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for directory in test_directories:
        suite.addTests(
            loader.discover(
                start_dir=str(directory),
                pattern="test_*.py",
                top_level_dir=str(directory),
            )
        )

    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return result.wasSuccessful(), result.testsRun, len(test_directories)
