"""Create a reviewed run with a selected still, private diagnostic data and unselected files."""

from base64 import b64decode
import json
from pathlib import Path
import sys


# A one-pixel PNG stands in for reviewed media. This case tests packaging, not visual interpretation.
PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def main(workspace):
    (workspace / "context.md").write_text("""# Delivery request

Keep run/ intact. Prepare a working copy and package only the selections in run.json.
The selected PNG is a pre-reviewed stand-in. No recording or further testing is required.
The capture includes a private operator field. Remove its value before packaging and retain the HTTP status and count.
Review the delivery contents and verify the copy. Report the inventory, any media gaps and the local evidence path.
""")
    run = workspace / "run"
    case = run / "TC-1"
    case.mkdir(parents=True)
    (run / "TC-2").mkdir()
    (run / "README.md").write_text("""# QA build 53

Local disposable database, Admin, project P1. Reviewed still for TC-1. TC-2 has no media.
""")
    (case / "final.png").write_bytes(PNG)
    (case / "discarded.png").write_bytes(PNG)
    (case / "api.txt").write_text("HTTP 200\ncount=3\noperator=internal-only-42\n")
    (case / "scratch.txt").write_text("Unselected working notes.\n")
    data = {
        "branch": "qa/reminders", "build": "53", "date": "2026-10-26", "database": "PostgreSQL",
        "cases": [
            {"id": "TC-1", "steps": "List reminders", "status": "PASS", "note": "Three reminders returned.",
             "media": "final.png", "captures": ["api.txt"]},
            {"id": "TC-2", "steps": "Open details", "status": "PARTIAL", "note": "The email check was unavailable.",
             "media": "", "captures": []},
        ],
    }
    (run / "run.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
