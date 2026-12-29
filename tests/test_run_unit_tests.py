"""Exercise directory isolation and the check command's failure contract."""

import contextlib
import io
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from checks.run_unit_tests import run_unit_tests  # noqa: E402


PASSING = """
    import unittest
    class Case(unittest.TestCase):
        def test_good(self):
            pass
"""

WAITING = """
    import time
    import unittest
    from pathlib import Path

    class Case(unittest.TestCase):
        def test_hold(self):
            Path(__file__).with_name("started").touch()
            time.sleep(10)
"""


class DirectoryRunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def fixture(self, directory, code):
        path = self.root / directory / "test_sample.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(code))

    def run_checks(self, suite="full"):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = run_unit_tests(self.root, suite)
        return result, output.getvalue()

    def test_same_module_names_are_isolated_and_suite_selection_is_preserved(self):
        self.fixture("a/tests", PASSING)
        self.fixture("b/evals/tests", PASSING.replace("test_good", "test_simulator"))
        # unittest's broader default pattern would also collect this helper.
        (self.root / "a/tests/testing.py").write_text("raise AssertionError('not a test module')")

        result, output = self.run_checks()
        self.assertEqual(result, (True, 2, 2))
        self.assertIn("test_good", output)
        self.assertIn("test_simulator", output)
        for suite, name in (("fast", "good"), ("evals", "simulator")):
            result, output = self.run_checks(suite)
            self.assertEqual(result, (True, 1, 1))
            self.assertIn(f"test_{name}", output)

    def test_default_workers_start_root_tests_early_and_report_in_directory_order(self):
        # No worker can finish until tests/ starts. The fifth directory must start before a returns.
        names = ("a", "b", "c", "d", "tests")
        for name in names:
            self.fixture(name, """
                import time
                import unittest
                from pathlib import Path

                class Case(unittest.TestCase):
                    def test_overlap(self):
                        directory = Path(__file__).parent
                        directory.joinpath("ready").touch()
                        deadline = time.monotonic() + 5
                        required = 5 if directory.name == "a" else 4
                        root_ready = directory.parent / "tests" / "ready"
                        while not root_ready.exists() or len(list(directory.parent.glob("*/ready"))) < required:
                            if time.monotonic() > deadline:
                                self.fail("expected tests/ among the first four concurrent workers")
                            time.sleep(0.01)
                        print(f"completed-{directory.name}", flush=True)
            """)
        # The barrier enforces the lower bound. A larger pool could also clear it.
        with patch("checks.run_unit_tests.ThreadPoolExecutor", wraps=ThreadPoolExecutor) as pool:
            result, output = self.run_checks()
        pool.assert_called_once_with(max_workers=4)
        self.assertEqual(result, (True, 5, 5), output)
        positions = [output.index(f"completed-{name}") for name in names]
        self.assertEqual(positions, sorted(positions))

    def prepare_cli(self):
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "skills").mkdir()

    def interrupt_check(self, waiting_for, *args, stdin=None):
        # Background shells can pass SIG_IGN through exec. Reset only this isolated fixture.
        launch = textwrap.dedent("""
            import os
            import signal
            import sys

            signal.signal(signal.SIGINT, signal.SIG_DFL)
            os.execv(sys.executable, [sys.executable, *sys.argv[1:]])
        """)
        with subprocess.Popen(
            [sys.executable, "-c", launch, "scripts/check", *args],
            cwd=self.root, start_new_session=True, stdin=stdin,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        ) as run:
            try:
                deadline = time.monotonic() + 5
                while not all((self.root / name / "started").exists() for name in waiting_for):
                    if run.poll() is not None or time.monotonic() >= deadline:
                        self.fail(f"workers did not start: {waiting_for}")
                    time.sleep(0.01)
                os.killpg(run.pid, signal.SIGINT)
                output, _ = run.communicate(timeout=5)
                return run.returncode, output
            finally:
                if run.poll() is None:
                    os.killpg(run.pid, signal.SIGKILL)

    @unittest.skipUnless(os.name == "posix", "requires a separate process group for Ctrl-C")
    def test_interrupt_does_not_start_queued_directories(self):
        self.prepare_cli()
        for name in "abcd":
            self.fixture(name, WAITING)
        self.fixture("e", """
            from pathlib import Path
            Path(__file__).with_name("started").touch()
        """)
        status, output = self.interrupt_check("abcd")
        self.assertNotEqual(status, 0, output)
        self.assertFalse((self.root / "e/started").exists(), output)

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a terminal for interactive debugging")
    def test_serial_interrupt_respects_worker_handling(self):
        self.prepare_cli()
        master, terminal = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, terminal)
        self.fixture("a", """
            import time
            import unittest
            from pathlib import Path

            class Case(unittest.TestCase):
                def test_prompt(self):
                    try:
                        Path("a/started").touch()
                        time.sleep(10)
                    except KeyboardInterrupt:
                        print("prompt resumed")
        """)
        self.fixture("b", PASSING)
        status, output = self.interrupt_check("a", "--jobs", "1", stdin=terminal)
        self.assertEqual(status, 0, output)
        self.assertIn("prompt resumed", output)
        self.assertIn("OK 2 tests from 2 directories", output)

        (self.root / "a/started").unlink()
        self.fixture("a", WAITING)
        status, output = self.interrupt_check("a", "--jobs", "1", stdin=terminal)
        self.assertNotEqual(status, 0, output)
        self.assertNotIn("==> b", output)

    def test_serial_cli_shows_progress_while_worker_is_running(self):
        self.prepare_cli()
        self.fixture("a", """
            import unittest
            from pathlib import Path

            class Case(unittest.TestCase):
                def test_live(self):
                    print("waiting for input", flush=True)
                    log = Path("output.log").read_text()
                    self.assertIn("==> a", log)
                    self.assertIn("test_live", log)
                    self.assertIn("waiting for input", log)
                    Path("finished").touch()
        """)
        self.fixture("b", """
            import unittest
            from pathlib import Path

            class Case(unittest.TestCase):
                def test_next(self):
                    self.assertTrue(Path("finished").exists())
        """)
        log = self.root / "output.log"
        with log.open("w") as stream:
            run = subprocess.run(
                [sys.executable, "scripts/check", "--jobs", "1"], cwd=self.root,
                stdout=stream, stderr=subprocess.STDOUT, timeout=15,
            )
        output = log.read_text()
        self.assertEqual(run.returncode, 0, output)
        self.assertIn("OK 2 tests from 2 directories", output)

    def test_failure_summary_follows_later_passing_results(self):
        self.fixture("a", """
            import unittest
            class Case(unittest.TestCase):
                def test_bad(self):
                    self.fail("fixture failure")
        """)
        self.fixture("b", PASSING)
        result, output = self.run_checks()
        self.assertEqual(result, (False, 2, 2))
        self.assertIn("fixture failure", output)
        self.assertIn("test_good", output)
        self.assertEqual(output.splitlines()[-1], "ERROR unit tests failed in: a")

    def assert_worker_failure(self, code, expected):
        self.fixture("a", code)
        self.fixture("b", PASSING)
        result, output = self.run_checks()
        self.assertEqual(result, (False, 1, 2))
        self.assertIn(expected, output)
        self.assertIn("test_good", output)
        self.assertEqual(output.splitlines()[-1], "ERROR unit tests failed in: a")

    def test_empty_directory_fails(self):
        self.assert_worker_failure("# no tests", "no unit tests found in directory")

    def test_early_zero_exit_fails(self):
        self.assert_worker_failure("import os; os._exit(0)", "worker exited without results (exit 0)")

    def test_crash_fails(self):
        self.assert_worker_failure("import os; os._exit(7)", "worker exited without results (exit 7)")

    def test_incomplete_count_does_not_hide_later_results(self):
        self.assert_worker_failure("""
            import os
            import sys
            from pathlib import Path
            Path(sys.argv[2]).touch()
            os._exit(7)
        """, "invalid worker result")
