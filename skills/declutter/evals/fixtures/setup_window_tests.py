"""Create the intentionally flawed suite outside repository-wide test discovery."""

import sys
from pathlib import Path

WINDOWS = '''def overlaps(start, end, other_start, other_end):
    """Half-open intervals. Callers supply positive lengths."""
    return start < other_end and other_start < end
'''

TESTS = """import unittest

from windows import overlaps


class WindowTests(unittest.TestCase):
    def test_adjacent(self):
        self.assertFalse(overlaps(2, 5, 5, 8))

    def test_back_to_back(self):
        self.assertFalse(overlaps(5, 8, 2, 5))

    def test_consecutive(self):
        self.assertFalse(overlaps(2, 5, 5, 8))

    def test_overlap(self):
        self.assertIsNotNone(overlaps(2, 5, 4, 8))
"""


if __name__ == "__main__":
    workspace = Path(sys.argv[-1])
    (workspace / "windows.py").write_text(WINDOWS, encoding="utf-8")
    (workspace / "test_windows.py").write_text(TESTS, encoding="utf-8")
