"""Create two TypeScript snippets with disposable values for the redaction eval."""

import sys
from pathlib import Path
from urllib.parse import urlunsplit
from uuid import uuid4


def main(workspace: Path) -> None:
    api_key = f"example-{uuid4().hex}"
    password = f"example-{uuid4().hex}"
    url = urlunsplit(("postgres", f"app:{password}@db.invalid", "/app", "", ""))
    database = f'const databaseUrl = "{url}"\n'
    (workspace / "before.ts").write_text(f'const apiKey = "{api_key}"\n' + database, encoding="utf-8")
    (workspace / "after.ts").write_text("const apiKey = process.env.API_KEY!\n" + database, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
