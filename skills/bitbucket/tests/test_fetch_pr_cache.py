import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "fetch_pr.py"
spec = importlib.util.spec_from_file_location("fetch_pr", SCRIPT_PATH)
fetch_pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_pr)


class ReviewCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.bundle = Path(directory.name) / "bundle"
        self.target = "main"
        self.comments = [{"id": 1, "content": {"raw": "Please check recovery."}}]

    def request(self, url, accept="application/json"):
        if url.endswith("/42"):
            return json.dumps({
                "id": 42,
                "state": "OPEN",
                "source": {"commit": {"hash": "abc"}},
                "destination": {"branch": {"name": self.target}, "commit": {"hash": "def"}},
                "comment_count": 1,
                "updated_on": "2026-08-28T13:30:00Z",
            })
        if url.endswith("/diff"):
            return ""
        return json.dumps({"values": self.comments if "/comments?" in url else []})

    def fetch(self, *options):
        args = ["fetch_pr.py", "https://bitbucket.org/team/repo/pull-requests/42", "--output-dir", str(self.bundle), *options]
        with (
            mock.patch.object(sys, "argv", args),
            mock.patch.object(fetch_pr, "load_env_file"),
            mock.patch.object(fetch_pr, "request", self.request),
            mock.patch.object(fetch_pr.os, "umask"),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            fetch_pr.main()

    def test_retarget_at_same_commit_invalidates_bundle(self):
        self.fetch()
        with mock.patch.object(fetch_pr, "fetch", side_effect=AssertionError("Unchanged PR downloaded again")):
            self.fetch()
        self.target = "release"
        self.fetch()
        metadata = json.loads((self.bundle / "metadata.json").read_text())
        self.assertEqual(metadata["summary"]["destination_branch"], "release")

    def test_refresh_picks_up_resolution_with_unchanged_pr_metadata(self):
        self.fetch()
        self.comments[0]["resolution"] = {}
        self.fetch("--refresh")
        comments = json.loads((self.bundle / "comments.json").read_text())
        self.assertTrue(comments[0]["resolved"])


if __name__ == "__main__":
    unittest.main()
