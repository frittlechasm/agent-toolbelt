from __future__ import annotations

import contextlib
import fcntl
import io
import os
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sync-skills"
SYNC = runpy.run_path(SCRIPT)
RSYNC_OPTIONS = SYNC["RSYNC_OPTIONS"]


class ChatGPTExportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        (self.repo / "skills").mkdir(parents=True)
        self.output = self.root / "exports"
        self.home = self.root / "home"
        self.addCleanup(patch.stopall)
        patch.dict(SYNC["main"].__globals__, {"REPO_ROOT": self.repo}).start()
        patch.object(Path, "home", return_value=self.home).start()

    def make_skill(
        self, name: str, agents: str = "all", machines: str = "all", private: bool = False,
    ) -> Path:
        parent = self.repo / "skills"
        if private:
            parent /= "private"
        skill = parent / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Test skill\nmetadata:\n"
            f"  agents: {agents}\n  machines: {machines}\n---\nInstructions.\n"
        )
        return skill

    def run_main(self, action: str, *options: str) -> tuple[int, str]:
        arguments = [str(SCRIPT), action, "--machine", "laptop", *options]
        output = io.StringIO()
        with patch.object(sys, "argv", arguments), contextlib.redirect_stdout(output):
            return SYNC["main"](), output.getvalue()

    def chatgpt(self, action: str) -> tuple[int, str]:
        return self.run_main(action, "--target", "chatgpt", "--output-dir", str(self.output))

    def test_local_and_cloud_routing_respect_agent_machine_and_private_skills(self) -> None:
        shared = self.make_skill("shared")
        pair = self.make_skill("local-pair", agents="claude, codex")
        trio = self.make_skill("local-trio", agents="claude, codex, antigravity", private=True)
        codex = self.make_skill("codex-cloud", agents="codex, chatgpt")
        claude = self.make_skill("claude-only", agents="claude")
        self.make_skill("chatgpt-only", agents="chatgpt,", private=True)
        self.make_skill("other-machine", machines="workstation")

        self.assertEqual(self.run_main("apply")[0], 0)
        for skill in (shared, pair, trio):
            self.assertEqual((self.home / ".agents/skills" / skill.name).resolve(), skill.resolve())
            self.assertEqual((self.home / ".claude/skills" / skill.name).resolve(), skill.resolve())
        self.assertEqual((self.home / ".codex/skills/codex-cloud").resolve(), codex.resolve())
        self.assertEqual((self.home / ".claude/skills/claude-only").resolve(), claude.resolve())
        self.assertFalse((self.home / ".agents/skills/chatgpt-only").exists())
        self.assertFalse((self.home / ".agents/skills/other-machine").exists())
        exports = self.repo / ".chatgpt/skills"
        self.assertFalse(exports.exists())

        self.assertEqual(self.run_main("apply", "--target", "chatgpt")[0], 0)
        self.assertEqual({path.name for path in exports.iterdir()}, {"shared.zip", "codex-cloud.zip", "chatgpt-only.zip"})

    def test_bundle_keeps_support_files_and_excludes_machine_local_files(self) -> None:
        skill = self.make_skill("portable")
        for relative in (
            ".env", ".env.local", "logins.txt", ".DS_Store", ".git/config", "scripts/helper.pyc",
            "scripts/__pycache__/helper.pyc", "scripts/.env.secret", "references/.DS_Store",
        ):
            path = skill / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("machine-local fixture\n")
        for relative in (".env.example", "logins.txt.example", "references/guide.md", "assets/template.txt", "scripts/helper.py"):
            path = skill / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("bundled fixture\n")
        (skill / "scripts/helper.py").chmod(0o755)

        self.chatgpt("apply")
        self.assertFalse(self.home.exists())

        with zipfile.ZipFile(self.output / "portable.zip") as archive:
            self.assertEqual(set(archive.namelist()), {
                "portable/SKILL.md", "portable/.env.example", "portable/logins.txt.example", "portable/references/guide.md",
                "portable/assets/template.txt", "portable/scripts/helper.py",
            })
            self.assertEqual(archive.read("portable/SKILL.md"), (skill / "SKILL.md").read_bytes())
            permissions = archive.getinfo("portable/scripts/helper.py").external_attr >> 16
            self.assertEqual(stat.S_IMODE(permissions), 0o755)

    def test_check_is_read_only_and_reports_content_and_permission_drift(self) -> None:
        skill = self.make_skill("portable")
        code, output = self.chatgpt("check")
        self.assertEqual(code, 1)
        self.assertIn("MISSING", output)
        self.assertFalse(self.output.exists())

        self.chatgpt("apply")
        destination = self.output / "portable.zip"
        original = destination.read_bytes()
        original_mtime = destination.stat().st_mtime_ns
        os.utime(skill / "SKILL.md", (1_000_000_000, 1_000_000_000))
        self.assertEqual(self.chatgpt("check")[0], 0)
        self.assertIn("OK", self.chatgpt("apply")[1])
        self.assertEqual(destination.stat().st_mtime_ns, original_mtime)

        (skill / "SKILL.md").write_text((skill / "SKILL.md").read_text() + "Updated.\n")
        code, output = self.chatgpt("check")
        self.assertEqual(code, 1)
        self.assertIn("DRIFT", output)
        self.assertEqual(destination.read_bytes(), original)
        self.assertEqual(self.chatgpt("apply")[0], 0)
        (skill / "SKILL.md").chmod(0o755)
        self.assertEqual(self.chatgpt("check")[0], 1)
        self.assertEqual(self.chatgpt("apply")[0], 0)
        self.assertEqual(self.chatgpt("check")[0], 0)

    def test_corrupt_zip_is_repaired_and_deleted_source_files_are_removed(self) -> None:
        skill = self.make_skill("portable")
        reference = skill / "reference.md"
        reference.write_text("Old reference.\n")
        self.chatgpt("apply")
        reference.unlink()
        self.assertEqual(self.chatgpt("check")[0], 1)
        self.chatgpt("apply")
        with zipfile.ZipFile(self.output / "portable.zip") as archive:
            self.assertNotIn("portable/reference.md", archive.namelist())
        (self.output / "portable.zip").write_bytes(b"broken archive")
        self.assertEqual(self.chatgpt("check")[0], 1)
        self.assertEqual(self.chatgpt("apply")[0], 0)
        self.assertEqual(self.chatgpt("check")[0], 0)

    def test_source_symlinks_are_rejected_before_any_export_is_written(self) -> None:
        self.make_skill("first")
        skill = self.make_skill("second")
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "file.txt").write_text("Outside fixture.\n")
        for target in (outside, outside / "file.txt"):
            with self.subTest(target=target):
                link = skill / "linked"
                link.symlink_to(target)
                with self.assertRaisesRegex(SystemExit, "cannot package symlink"):
                    self.chatgpt("apply")
                self.assertFalse(self.output.exists())
                link.unlink()

    def test_destination_symlink_is_replaced_without_modifying_its_target(self) -> None:
        self.make_skill("portable")
        outside = self.root / "outside.zip"
        outside.write_bytes(b"leave this alone")
        self.output.mkdir()
        destination = self.output / "portable.zip"
        destination.symlink_to(outside)

        self.assertIn("LINK", self.chatgpt("check")[1])
        self.assertEqual(self.chatgpt("apply")[0], 0)
        self.assertFalse(destination.is_symlink())
        self.assertEqual(outside.read_bytes(), b"leave this alone")

    def test_invalid_options_do_not_create_exports_or_local_installs(self) -> None:
        skill = self.make_skill("portable")
        for options in (
            ("--skill", "not-real"),
            ("--target", "chatgpt", "--host", "workstation"),
            ("--output-dir", str(self.output)),
            ("--target", "chatgpt", "--output-dir", str(skill / "exports")),
        ):
            with self.subTest(options=options), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    self.run_main("apply", *options)
                self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.home.exists())
        self.assertFalse((skill / "exports").exists())

    def test_failed_atomic_replace_preserves_previous_zip_and_cleans_temporary_file(self) -> None:
        skill = self.make_skill("portable")
        self.chatgpt("apply")
        destination = self.output / "portable.zip"
        original = destination.read_bytes()
        (skill / "SKILL.md").write_text((skill / "SKILL.md").read_text() + "Updated.\n")

        with patch.object(Path, "replace", side_effect=OSError("fixture replace failure")):
            with self.assertRaises(OSError):
                self.chatgpt("apply")

        self.assertEqual(destination.read_bytes(), original)
        self.assertEqual(list(self.output.iterdir()), [destination])
        self.assertEqual(self.chatgpt("apply")[0], 0)

    def test_antigravity_requires_the_shared_local_agent_pair(self) -> None:
        self.make_skill("unsupported", agents="codex, antigravity")
        with self.assertRaisesRegex(SystemExit, "unsupported agents metadata"):
            self.run_main("apply")

    def test_grouped_skills_keep_flat_install_and_export_names(self) -> None:
        shared = self.make_skill("mailbox-review/grouped-shared", private=True)
        self.make_skill("mailbox-review/grouped-chatgpt", agents="chatgpt", private=True)
        # Groups are one level deep; a group inside a group is not scanned.
        self.make_skill("mailbox-review/nested/too-deep", private=True)

        self.assertEqual(self.run_main("apply")[0], 0)
        self.assertEqual((self.home / ".agents/skills/grouped-shared").resolve(), shared.resolve())
        self.assertFalse((self.home / ".agents/skills/grouped-chatgpt").exists())
        self.assertFalse((self.home / ".agents/skills/too-deep").exists())
        self.assertEqual(self.chatgpt("apply")[0], 0)
        self.assertEqual(
            {path.name for path in self.output.iterdir()},
            {"grouped-shared.zip", "grouped-chatgpt.zip"},
        )
        with zipfile.ZipFile(self.output / "grouped-chatgpt.zip") as archive:
            self.assertEqual(archive.namelist(), ["grouped-chatgpt/SKILL.md"])

    def make_stale_installs(self) -> None:
        """Install skills that metadata no longer selects, next to third-party installs."""
        self.make_skill("kept")
        moved = self.make_skill("now-cloud-only", agents="chatgpt", private=True)
        self.make_skill("other-machine", agents="codex", machines="workstation")
        self.make_skill("vendor-collision", machines="workstation")
        for root in (".agents/skills", ".claude/skills", ".codex/skills"):
            (self.home / root).mkdir(parents=True)
        (self.home / ".agents/skills/now-cloud-only").symlink_to(moved)
        (self.home / ".claude/skills/now-cloud-only").symlink_to("../../.agents/skills/now-cloud-only")
        (self.home / ".codex/skills/other-machine").mkdir()
        # Third-party and agent-managed entries must survive pruning.
        for relative in (".agents/skills/vendor", ".agents/skills/vendor-collision", ".codex/skills/.system"):
            (self.home / relative).mkdir()
        (self.home / ".claude/skills/vendor").symlink_to("../../.agents/skills/vendor")
        (self.home / ".agents/.skill-lock.json").write_text(
            '{"version": 3, "skills": {"vendor": {}, "vendor-collision": {}}}'
        )

    def assert_only_stale_installs_removed(self) -> None:
        for relative in (".agents/skills/now-cloud-only", ".claude/skills/now-cloud-only", ".codex/skills/other-machine"):
            self.assertFalse(os.path.lexists(self.home / relative), relative)
        for relative in (
            ".agents/skills/vendor", ".claude/skills/vendor", ".agents/skills/vendor-collision",
            ".codex/skills/.system",
        ):
            self.assertTrue(os.path.lexists(self.home / relative), relative)
        self.assertTrue((self.repo / "skills/private/now-cloud-only/SKILL.md").is_file())

    def test_check_reports_stale_installs_and_apply_removes_only_ours(self) -> None:
        self.make_stale_installs()

        code, output = self.run_main("check")
        self.assertEqual(code, 1)
        self.assertIn("STALE   now-cloud-only", output)
        self.assertNotIn("vendor", output)
        self.assertTrue((self.home / ".codex/skills/other-machine").exists())

        self.make_skill("untouched")
        code, output = self.run_main("apply", "--skill", "kept")
        self.assertEqual(code, 0)
        self.assertFalse((self.home / ".agents/skills/untouched").exists())
        self.assertNotIn("STALE", output)
        self.assertTrue((self.home / ".codex/skills/other-machine").exists())

        code, output = self.run_main("apply")
        self.assertEqual(code, 0)
        self.assertIn("REMOVED other-machine", output)
        self.assert_only_stale_installs_removed()
        self.assertTrue((self.home / ".agents/skills/kept").is_symlink())
        self.assertEqual(self.run_main("check")[0], 0)

    def commit_repo(self) -> None:
        git = ["git", "-C", str(self.repo), "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "fixture"]):
            subprocess.run([*git, *command], check=True)

    def test_prune_uses_skill_history_and_ignores_nested_fixtures(self) -> None:
        self.make_skill("kept")
        retired = self.make_skill("retired")
        self.make_skill("mailbox-review/grouped")
        for relative in ("skills/kept/evals/fixtures/deep/SKILL.md", "tests/vendor/SKILL.md"):
            fixture = self.repo / relative
            fixture.parent.mkdir(parents=True)
            fixture.write_text("fixture")
        self.commit_repo()
        shutil.rmtree(retired)
        self.assertEqual(SYNC["owned_skill_names"](), {"kept", "grouped", "retired"})
        (self.home / ".agents/skills/retired").mkdir(parents=True)
        (self.home / ".claude/skills").mkdir(parents=True)
        (self.home / ".claude/skills/retired").symlink_to("../../.agents/skills/retired")

        code, output = self.run_main("apply")

        self.assertEqual(code, 0)
        self.assertIn("REMOVED retired", output)
        self.assertFalse(os.path.lexists(self.home / ".agents/skills/retired"))
        self.assertFalse(os.path.lexists(self.home / ".claude/skills/retired"))

    def local_ssh(self, host: str, script: str) -> subprocess.CompletedProcess:
        """Run a remote script with a POSIX shell and the fixture home."""
        return subprocess.run(
            ["sh", "-s"], input=script.encode(), env={**os.environ, "HOME": str(self.home)},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )

    def test_symlinked_source_directory_stops_install(self) -> None:
        skill = self.make_skill("linked")
        outside = self.root / "outside"
        skill.rename(outside)
        skill.symlink_to(outside)
        with self.assertRaisesRegex(SystemExit, "symlink"):
            self.run_main("apply")
        self.assertFalse((self.home / ".agents/skills/linked").is_symlink())

    def test_apply_holds_exclusive_lock_from_selection_through_pruning(self) -> None:
        self.make_skill("shared")
        contender = os.open(self.repo, os.O_RDONLY)
        self.addCleanup(os.close, contender)
        phases = []

        def check_lock(function):
            def checked(*args, **kwargs):
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(contender, fcntl.LOCK_SH | fcntl.LOCK_NB)
                phases.append(function.__name__)
                return function(*args, **kwargs)
            return checked

        hooks = {name: check_lock(SYNC[name]) for name in ("skills_for", "prune_local")}
        with patch.dict(SYNC["main"].__globals__, hooks):
            self.assertEqual(self.run_main("apply")[0], 0)
        self.assertEqual(phases, ["skills_for", "prune_local"])
        fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_queued_apply_rechecks_sources_before_selection(self) -> None:
        skill = self.make_skill("shared", private=True)
        guard = self.root / "check sources"
        guard.write_text('#!/bin/sh\ntest ! -e "$1/skills/private/shared/unfinished"\n')
        guard.chmod(0o755)
        holder = os.open(self.repo, os.O_RDONLY)
        self.addCleanup(os.close, holder)

        def edit_during_wait(_):
            (skill / "unfinished").touch()
            fcntl.flock(holder, fcntl.LOCK_UN)

        for target in ([], ["--host", "workstation"]):
            with self.subTest(target=target):
                (skill / "unfinished").unlink(missing_ok=True)
                fcntl.flock(holder, fcntl.LOCK_EX)
                sync = Mock(return_value=0)
                with patch.dict(SYNC["main"].__globals__, {"run_sync": sync}):
                    with patch("time.sleep", side_effect=edit_during_wait), contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(self.run_main("apply", "--source-check", str(guard), *target)[0], 0)
                    sync.assert_not_called()
                    (skill / "unfinished").unlink()
                    self.assertEqual(self.run_main("apply", "--source-check", str(guard), *target)[0], 0)
                    sync.assert_called_once()

    def test_busy_checkout_times_out_before_install_and_accepts_retry(self) -> None:
        self.make_skill("shared")
        holder = os.open(self.repo, os.O_RDONLY)
        self.addCleanup(os.close, holder)
        fcntl.flock(holder, fcntl.LOCK_EX)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), patch("time.monotonic", side_effect=[0, 1, 61]), patch("time.sleep"):
            with self.assertRaisesRegex(SystemExit, "lock timed out"):
                self.run_main("apply")
        self.assertEqual(stderr.getvalue().count("Waiting"), 1)
        self.assertFalse(self.home.exists())
        fcntl.flock(holder, fcntl.LOCK_UN)
        self.assertEqual(self.run_main("apply")[0], 0)

    def test_link_repair_preserves_local_and_remote_credentials(self) -> None:
        skill = self.make_skill("shared")
        link = self.home / ".claude/skills/shared"
        env = link / "nested/.env.local"
        env.parent.mkdir(parents=True)
        env.write_text("fixture")
        with self.assertRaisesRegex(SystemExit, "shared.*[.]env"):
            self.run_main("apply")
        self.assertEqual(env.read_text(), "fixture")
        with patch.dict(SYNC["main"].__globals__, {"run_ssh": self.local_ssh}):
            with self.assertRaisesRegex(SystemExit, "shared.*[.]env"):
                SYNC["update_remote_links"]("workstation", [(skill, {"all"})])
            self.assertEqual(env.read_text(), "fixture")
            env.rename(env.with_name(".env.example"))
            logins = link / "logins.txt"
            logins.write_text("local fixture")
            with self.assertRaisesRegex(SystemExit, "shared.*logins"):
                SYNC["update_remote_links"]("workstation", [(skill, {"all"})])
            with self.assertRaisesRegex(SystemExit, "shared.*logins"):
                self.run_main("apply")
            self.assertEqual(logins.read_text(), "local fixture")
            logins.rename(link / "logins.txt.example")
            SYNC["update_remote_links"]("workstation", [(skill, {"all"})])
        self.assertTrue(link.is_symlink())

    def test_failed_verification_leaves_stale_installs_in_place(self) -> None:
        self.make_stale_installs()
        stale = self.home / ".codex/skills/other-machine"
        with patch.dict(SYNC["main"].__globals__, {"check_local": lambda selected: False}):
            self.assertEqual(self.run_main("apply")[0], 1)
        self.assertTrue(stale.exists())
        with patch.dict(SYNC["main"].__globals__, {
            "run_ssh": self.local_ssh, "require_remote_rsync": lambda host: None,
            "apply_remote": lambda host, selected: None, "check_remote": lambda host, selected: False,
        }):
            self.assertEqual(self.run_main("apply", "--host", "workstation")[0], 1)
        self.assertTrue(stale.exists())

    def test_inconsistent_batch_does_not_report_clean(self) -> None:
        skills = [self.make_skill("first"), self.make_skill("second")]
        rsync = Mock(side_effect=[b"unrecognized output", b"", b""])
        with patch.dict(SYNC["main"].__globals__, {"rsync_skills": rsync}):
            with self.assertRaisesRegex(SystemExit, "inconsistent rsync checks"):
                SYNC["changed_skills"]("workstation", ".agents/skills", skills)

    def test_incomplete_itemized_output_cannot_hide_drift(self) -> None:
        skills = [self.make_skill(name) for name in ("first", "second", "third")]
        # The initial listing omits the second change. The remaining batch still has drift.
        first = b">fc........ first/SKILL.md"
        second = b"*deleting   second/old"
        rsync = Mock(side_effect=[first, second, first, second, b""])
        with patch.dict(SYNC["main"].__globals__, {"rsync_skills": rsync}):
            self.assertEqual(SYNC["changed_skills"]("workstation", ".agents/skills", skills), skills[:2])
        self.assertEqual(rsync.call_args_list[1].args[0], skills[1:])

    @contextlib.contextmanager
    def local_rsync(self):
        # Let rsync start a real receiver under the fixture home instead of using the network.
        ssh = self.root / "ssh"
        ssh.write_text(
            '#!/bin/sh\nset -eu\nwhile [ "$1" != workstation ]; do shift; done\nshift\n'
            'cd "$FIXTURE_HOME"\necho "$@" >> calls\n[ ! -f fail-rsync ] || exit 12\nexec "$@"\n'
        )
        ssh.chmod(0o755)
        env = {"PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}", "FIXTURE_HOME": str(self.home)}
        with patch.dict(os.environ, env), patch.dict(SYNC["main"].__globals__, {"run_ssh": self.local_ssh}):
            yield self.home / "calls"

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_remote_sync_preserves_file_times_and_checks_content(self) -> None:
        source = self.make_skill("sample") / "SKILL.md"
        stamp = 1_600_000_000
        os.utime(source, (stamp, stamp))
        installed = self.home / ".agents/skills/sample/SKILL.md"
        self.home.mkdir()
        remote = ("--host", "workstation")
        with self.local_rsync():
            code, output = self.run_main("apply", *remote)
            self.assertEqual(code, 0, output)
            self.assertEqual(installed.stat().st_mtime, stamp)

            # Machine-local files can change directory times independently.
            (installed.parent / ".env").touch()
            os.utime(installed.parent, (stamp, stamp))
            self.assertEqual(self.run_main("check", *remote)[0], 0)

            installed.write_bytes(b"X" + source.read_bytes()[1:])
            os.utime(installed, (stamp, stamp))
            code, output = self.run_main("check", *remote)
            self.assertEqual(code, 1)
            self.assertIn("DRIFT   sample", output)

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_private_logins_sync_only_to_the_designated_ignored_destination(self) -> None:
        skill = self.make_skill("example", private=True)
        manifest = skill / "SKILL.md"
        original = manifest.read_text()
        manifest.write_text(original.replace("metadata:\n", "metadata:\n  logins-host: workstation\n"))
        login = skill / "logins.txt"
        login.write_text("source fixture")
        login.chmod(0o600)
        (skill / ".env").touch()
        (skill / "nested").mkdir()
        (skill / "nested/logins.txt").touch()
        (self.make_skill("other", private=True) / "logins.txt").touch()
        dest = self.home / ".agents/skills/example/logins.txt"
        dest.parent.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.home)], check=True)
        remote = ("--host", "workstation")

        with self.local_rsync():
            with self.assertRaisesRegex(SystemExit, "ignored"):
                self.run_main("apply", *remote)
            self.assertFalse(dest.exists())
            dest.write_text("previous fixture")
            subprocess.run(["git", "add", "--", str(dest)], cwd=self.home, check=True)
            (self.home / ".gitignore").write_text("**/example/logins.txt\n")
            with self.assertRaisesRegex(SystemExit, "ignored"):
                self.run_main("apply", *remote)
            self.assertEqual(dest.read_text(), "previous fixture")
            subprocess.run(["git", "rm", "-q", "--cached", "--", str(dest)], cwd=self.home, check=True)
            login.chmod(0o644)
            with self.assertRaisesRegex(SystemExit, "owner-only"):
                self.run_main("apply", *remote)
            login.chmod(0o600)
            self.assertEqual(self.run_main("apply", *remote)[0], 0)
            self.assertEqual(dest.read_text(), "source fixture")
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)
            self.assertFalse((dest.parent / ".env").exists())
            self.assertFalse((dest.parent / "nested/logins.txt").exists())
            self.assertFalse((self.home / ".agents/skills/other/logins.txt").exists())

            login.write_text("new fixture")
            self.assertIn("DRIFT   example", self.run_main("check", *remote)[1])
            self.assertEqual(self.run_main("apply", *remote, "--skill", "example")[0], 0)
            self.assertEqual(dest.read_text(), "new fixture")
            login.unlink()
            self.assertEqual(self.run_main("apply", *remote)[0], 0)
            self.assertEqual(dest.read_text(), "new fixture")
            login.write_text("different host")
            login.chmod(0o600)
            manifest.write_text(manifest.read_text().replace("logins-host: workstation", "logins-host: laptop"))
            self.assertEqual(self.run_main("apply", *remote)[0], 0)
            self.assertEqual(dest.read_text(), "new fixture")

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_failed_probe_keeps_shared_link_until_claude_only_retry(self) -> None:
        self.make_skill("shared", agents="claude")
        original = self.home / ".agents/skills/shared"
        original.mkdir(parents=True)
        (original / "SKILL.md").write_text("previous install")
        link = self.home / ".claude/skills/shared"
        link.parent.mkdir(parents=True)
        link.symlink_to("../../.agents/skills/shared")
        options = ("--host", "workstation", "--skill", "shared")
        failure = self.home / "fail-rsync"
        failure.touch()
        with self.local_rsync() as calls:
            with self.assertRaisesRegex(SystemExit, "rsync failed"):
                self.run_main("apply", *options)
            self.assertTrue(link.is_symlink())
            self.assertEqual((link / "SKILL.md").read_text(), "previous install")
            failure.unlink()
            calls.write_text("")
            self.assertEqual(self.run_main("apply", *options)[0], 0)
            self.assertEqual(len(calls.read_text().splitlines()), 3)  # probe, copy, verification
        self.assertFalse(link.is_symlink())
        self.assertEqual((original / "SKILL.md").read_text(), "previous install")

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_second_copy_failure_preserves_working_link_and_skips_pruning(self) -> None:
        self.make_skill("first", agents="codex")
        self.make_skill("shared", agents="claude")
        self.make_skill("retired", machines="elsewhere")
        shared = self.home / ".agents/skills/shared"
        shared.mkdir(parents=True)
        (shared / "SKILL.md").write_text("existing skill")
        link = self.home / ".claude/skills/shared"
        link.parent.mkdir(parents=True)
        link.symlink_to("../../.agents/skills/shared")
        stale = shared.parent / "retired"
        stale.mkdir()
        failure = self.home / "fail-rsync"

        def fail_second_copy(batch, host, root, dry_run):
            if root == ".claude/skills" and not dry_run:
                failure.touch()
            return SYNC["rsync_skills"](batch, host, root, dry_run)

        with self.local_rsync():
            with patch.dict(SYNC["main"].__globals__, {"rsync_skills": fail_second_copy}):
                with self.assertRaisesRegex(SystemExit, "rsync failed"):
                    self.run_main("apply", "--host", "workstation")
            self.assertTrue((self.home / ".codex/skills/first/SKILL.md").exists())
            self.assertTrue(link.is_symlink())
            self.assertTrue(stale.exists())
            failure.unlink()
            self.assertEqual(self.run_main("apply", "--host", "workstation")[0], 0)
            self.assertFalse(link.is_symlink())
            self.assertFalse(stale.exists())

    @unittest.skipUnless(shutil.which("rsync"), "rsync is required")
    def test_real_rsync_batches_by_root_and_limits_deletion_to_selected_skills(self) -> None:
        self.make_skill("shared")
        self.make_skill("group/second", private=True)
        self.make_skill("third")
        self.make_skill("fourth")
        self.make_skill("solo", agents="codex")
        shared = self.home / ".agents/skills/shared"
        shared.mkdir(parents=True)
        (shared / "obsolete").touch()
        (shared / ".env").write_text("keep")
        vendor = shared.parent / "vendor"
        vendor.mkdir()
        (vendor / "file").touch()

        with self.local_rsync() as calls:
            remote = ("--host", "workstation")
            self.assertEqual(self.run_main("apply", *remote)[0], 0)
            # One preflight, two copies and two verification calls.
            self.assertEqual(len(calls.read_text().splitlines()), 5)
            self.assertFalse((shared / "obsolete").exists())
            self.assertEqual((shared / ".env").read_text(), "keep")
            self.assertTrue((vendor / "file").exists())
            self.assertTrue((self.home / ".codex/skills/solo/SKILL.md").is_file())
            second = shared.parent / "second/SKILL.md"
            self.assertTrue(second.is_file())
            self.assertTrue((self.home / ".claude/skills/second").is_symlink())
            calls.write_text("")
            self.assertEqual(self.run_main("check", *remote)[0], 0)
            self.assertEqual(len(calls.read_text().splitlines()), 2)

            second.write_text("drift")
            calls.write_text("")
            code, output = self.run_main("check", *remote)
            self.assertEqual(code, 1)
            # One clean root, one dirty root, its unaffected group and the changed skill.
            self.assertEqual(len(calls.read_text().splitlines()), 4)
            self.assertIn("DRIFT   second", output)
            self.assertNotIn("DRIFT   shared", output)
            (shared / "SKILL.md").write_text("also changed")
            code, output = self.run_main("check", *remote)
            self.assertEqual(code, 1)
            self.assertIn("DRIFT   second", output)
            self.assertIn("DRIFT   shared", output)
            self.assertEqual(self.run_main("apply", *remote, "--skill", "shared")[0], 0)
            self.assertEqual(second.read_text(), "drift")
            self.assertEqual(self.run_main("apply", *remote)[0], 0)
            self.assertEqual(self.run_main("check", *remote)[0], 0)

    def prune_remote(self, apply: bool) -> tuple[bool, str]:
        selected = SYNC["skills_for"]("laptop")
        selected = [(skill, agents - {"chatgpt"}) for skill, agents in selected if agents - {"chatgpt"}]
        output = io.StringIO()
        with patch.dict(SYNC["main"].__globals__, {"run_ssh": self.local_ssh}), contextlib.redirect_stdout(output):
            return SYNC["prune_remote"]("workstation", selected, apply=apply), output.getvalue()

    def test_remote_prune_removes_only_ours(self) -> None:
        self.make_stale_installs()
        (self.home / ".codex/skills/other-machine/.env.example").write_text("TOKEN=\n")
        clean, output = self.prune_remote(apply=False)
        self.assertFalse(clean)
        self.assertIn("STALE   now-cloud-only -> workstation:~/.agents/skills/now-cloud-only", output)
        self.assertTrue(self.prune_remote(apply=True)[0])
        self.assert_only_stale_installs_removed()

    def test_stale_copies_with_machine_local_env_files_are_kept(self) -> None:
        self.make_stale_installs()
        (self.home / ".codex/skills/other-machine/.env").write_text("TOKEN=fixture\n")

        clean, output = self.prune_remote(apply=True)
        self.assertFalse(clean)
        self.assertIn("KEPT    other-machine -> workstation:~/.codex/skills/other-machine", output)
        self.assertTrue((self.home / ".codex/skills/other-machine/.env").is_file())
        self.assertFalse(os.path.lexists(self.home / ".agents/skills/now-cloud-only"))

        code, output = self.run_main("apply")
        self.assertEqual(code, 1)
        self.assertIn("KEPT    other-machine", output)
        self.assertTrue((self.home / ".codex/skills/other-machine/.env").is_file())

    def test_invalid_lock_stops_pruning(self) -> None:
        self.make_stale_installs()
        lock = self.home / ".agents/.skill-lock.json"
        lock.write_text("")
        for prune in (lambda: self.prune_remote(apply=True), lambda: self.run_main("apply")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                prune()
        lock.chmod(0)
        self.addCleanup(lock.chmod, 0o644)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.prune_remote(apply=True)
        self.assertTrue((self.home / ".agents/skills/vendor-collision").exists())
        self.assertTrue((self.home / ".codex/skills/other-machine").exists())

    def test_stale_login_files_survive_pruning(self) -> None:
        self.make_stale_installs()
        logins = self.home / ".codex/skills/other-machine/logins.txt"
        logins.write_text("local fixture")
        self.assertFalse(self.prune_remote(apply=True)[0])
        self.assertEqual(self.run_main("apply")[0], 1)
        self.assertEqual(logins.read_text(), "local fixture")

    def test_unreadable_local_copy_stops_pruning(self) -> None:
        self.make_stale_installs()
        hidden = self.home / ".codex/skills/other-machine/hidden"
        hidden.mkdir()
        hidden.chmod(0)
        self.addCleanup(hidden.chmod, 0o755)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_main("apply")
        self.assertTrue(hidden.exists())
        self.assertTrue(os.path.lexists(self.home / ".agents/skills/now-cloud-only"))

    def test_only_direct_children_of_install_roots_are_candidates(self) -> None:
        self.make_skill("retired-name", agents="chatgpt")
        # A remote entry named "odd\nretired-name" lists as these two lines.
        installed = [".agents/skills/odd", "retired-name", ".agents/skills/retired-name"]
        self.assertEqual(SYNC["stale_installs"](installed, [], None), [".agents/skills/retired-name"])

    def test_install_root_inside_checkout_stops_pruning(self) -> None:
        self.make_skill("kept")
        (self.home / ".codex").mkdir(parents=True)
        (self.home / ".codex/skills").symlink_to(self.repo / "skills")
        for options in (("check",), ("apply",), ("apply", "--skill", "kept")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_main(*options)
        self.assertTrue((self.repo / "skills/kept/SKILL.md").is_file())
        self.assertFalse(os.path.lexists(self.home / ".agents/skills/kept"))

    def test_failed_remote_credential_scan_stops_pruning(self) -> None:
        self.make_stale_installs()
        (self.home / ".codex/skills/other-machine/.env").write_text("TOKEN=fixture\n")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        (bin_dir / "find").write_text("#!/bin/sh\nexit 1\n")
        (bin_dir / "find").chmod(0o755)
        with patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.prune_remote(apply=True)
        self.assertTrue((self.home / ".codex/skills/other-machine/.env").is_file())
        self.assertTrue(os.path.lexists(self.home / ".agents/skills/now-cloud-only"))


@unittest.skipUnless(shutil.which("rsync"), "rsync is required")
class SyncFiltersTest(unittest.TestCase):
    def test_machine_local_files_are_preserved_and_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination" / source.name
            source.mkdir()
            destination.mkdir(parents=True)

            (source / ".env").write_text("source-machine-credential\n")
            (source / ".env.local").write_text("source-machine-override\n")
            (source / ".env.example").write_text("documented-variable=\n")
            (source / "logins.txt").write_text("source fixture")
            (source / "logins.txt.example").touch()
            (destination / "logins.txt").write_text("destination fixture")
            (source / "SKILL.md").write_text("current skill\n")
            source_cache = source / "scripts" / "__pycache__"
            source_cache.mkdir(parents=True)
            (source_cache / "helper.pyc").write_bytes(b"source cache")

            (destination / ".env").write_text("destination-machine-credential\n")
            (destination / ".env.local").write_text("destination-machine-override\n")
            destination_cache = destination / "scripts" / "__pycache__"
            destination_cache.mkdir(parents=True)
            (destination_cache / "helper.pyc").write_bytes(b"destination cache")
            (destination / "stale-managed-file.txt").write_text("remove me\n")

            self.run_rsync(source, destination)
            self.assertEqual((destination / "logins.txt").read_text(), "destination fixture")
            self.assertTrue((destination / "logins.txt.example").exists())

            self.assertEqual(
                (destination / ".env").read_text(),
                "destination-machine-credential\n",
            )
            self.assertEqual(
                (destination / ".env.local").read_text(),
                "destination-machine-override\n",
            )
            self.assertEqual(
                (destination / ".env.example").read_text(),
                "documented-variable=\n",
            )
            self.assertEqual(
                (destination_cache / "helper.pyc").read_bytes(),
                b"destination cache",
            )
            self.assertEqual((destination / "SKILL.md").read_text(), "current skill\n")
            self.assertFalse((destination / "stale-managed-file.txt").exists())

            dry_run = self.run_rsync(source, destination, "--dry-run")
            self.assertEqual(dry_run.stdout, b"")

    def run_rsync(
        self,
        source: Path,
        destination: Path,
        *extra_options: str,
    ) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [
                "rsync",
                *RSYNC_OPTIONS,
                "--itemize-changes",
                *extra_options,
                "--",
                str(source),
                f"{destination.parent}/",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
