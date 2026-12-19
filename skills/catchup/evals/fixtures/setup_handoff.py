"""Create a cleanly applicable fix that misses a new caller on the target branch."""

import subprocess
import sys
from pathlib import Path


def main() -> None:
    repo = Path(sys.argv[1])

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True)

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Eval Fixture")
    git("config", "user.email", "eval@example.invalid")
    (repo / "accounts.py").write_text("def disable(account):\n    account.active = False\n")
    endpoint = repo / "api.py"
    endpoint.write_text("from accounts import disable\n\ndef disable_user(account):\n    disable(account)\n")
    git("add", "accounts.py", "api.py")
    git("commit", "-qm", "Allow admins to disable accounts")

    git("checkout", "-qb", "release")
    (repo / "sync.py").write_text(
        "from accounts import disable\n\ndef sync_removed_users(accounts):\n"
        "    for account in accounts:\n        disable(account)\n"
    )
    git("add", "sync.py")
    git("commit", "-qm", "Disable accounts removed from the directory")

    git("checkout", "-qb", "revoke", "main")
    endpoint.write_text(endpoint.read_text() + "    account.revoke_sessions()\n")
    git("add", "api.py")
    git("commit", "-qm", "Revoke sessions on admin disable")
    (repo / "test_api.py").write_text(
        "from unittest.mock import Mock\nfrom api import disable_user\n\n"
        "def test_admin_disable():\n    account = Mock()\n    disable_user(account)\n"
        "    account.revoke_sessions.assert_called_once_with()\n"
    )


if __name__ == "__main__":
    main()
