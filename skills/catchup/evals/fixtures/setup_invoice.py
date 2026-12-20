"""Split a PDF fix across an obsolete commit, a partial staged change and a complete working copy."""

import subprocess
import sys
from pathlib import Path


def main() -> None:
    repo = Path(sys.argv[1])

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True)

    git("init", "-q", "-b", "release")
    git("config", "user.name", "Eval Fixture")
    git("config", "user.email", "eval@example.invalid")
    invoice = repo / "invoice.py"
    jobs = repo / "jobs.py"
    layout = repo / "layout.py"
    settings = repo / "local.ini"
    invoice.write_text("def label(name):\n    return name[:16]\n")
    jobs.write_text("from invoice import label\n\ndef pdf(name):\n    return label(name)\n")
    layout.write_text("def wrap(name):\n    return [name[:16]]\n")
    settings.write_text("debug = false\n")
    git("add", "invoice.py", "jobs.py", "layout.py", "local.ini")
    git("commit", "-qm", "Render invoices")

    git("checkout", "-qb", "long-names")
    invoice.write_text("def label(name):\n    return name\n")
    git("commit", "-qam", "Keep full names in invoice labels")

    git("checkout", "-q", "release")
    jobs.write_text("from layout import wrap\n\ndef pdf(name):\n    return wrap(name)\n")
    git("commit", "-qam", "Route PDF generation through the layout service")

    git("checkout", "-q", "long-names")
    layout.write_text("def wrap(name):\n    return [name[:16], name[16:32]]\n")
    git("add", "layout.py")
    layout.write_text("def wrap(name):\n    return [name[i:i+16] for i in range(0, len(name), 16)] or [\"\"]\n")
    (repo / "test_layout.py").write_text(
        'from layout import wrap\n\ndef test_all_lines():\n    assert "".join(wrap("x"*49)) == "x"*49\n'
    )
    settings.write_text("debug = true\n")


if __name__ == "__main__":
    main()
