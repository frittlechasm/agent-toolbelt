# agent-toolbelt

Reusable agent skills and supporting utilities.

## Skills

Browse the [public skill sources](skills/) for descriptions and usage. The install command below can list the available skills.

The `metadata` block in each `SKILL.md` controls where a skill goes:

- `agents: all`: shared local install and ChatGPT export.
- `agents: claude, codex` or `agents: claude, codex, antigravity`: shared local install.
- `agents: claude` or `agents: codex`: only that agent.
- `agents: chatgpt`: ChatGPT export only.
- `machines`: machine names allowed for installs or exports, or `all`.

List explicit local agents when a skill or one of its dependencies needs credentials, private services, machine-specific paths,
installed CLIs, or local history. [ChatGPT skills can include bundled scripts][chatgpt-upload].

## Install

Use `npx skills` for a one-off installation:

```bash
# List available skills
npx skills add frittlechasm/agent-toolbelt --list

# Install one skill
npx skills add frittlechasm/agent-toolbelt --skill <skill-name> -y

# Install every skill
npx skills add frittlechasm/agent-toolbelt --skill '*' -y
```

For a maintained checkout, edit `skills/<name>/` and use `sync-skills` below.
Do not sync unfinished changes to remote hosts or ChatGPT ZIPs.

## Scripts

| Command | What it does |
| --- | --- |
| `./scripts/check` | Validates skills and evals, then runs every Python unit test. Releases run this. |
| `./scripts/check --suite fast` | Same validation, without the eval simulator tests. Use it while working. |
| `./scripts/check --suite evals` | Same validation, with only the eval simulator tests. |
| `./scripts/eval triggers [skill ...]` | Prepares trigger evals for the calling agent. |
| `./scripts/eval workflows [skill ...]` | Prepares workflow evals and isolated workspaces. |
| `./scripts/eval portfolio` | Prepares full-catalog routing checks and offline multi-skill workflows. |
| `./scripts/eval portfolio --score run.json` | Scores a recorded run against the current portfolio. |
| `./scripts/sync-skills check [--host <host>] [--skill <name>]` | Reports missing, changed, mislinked, or stale installs. |
| `./scripts/sync-skills apply [--host <host>] [--skill <name>]` | Installs skills for the selected machine and removes stale installs. |

Checks run up to four test directories concurrently. Each directory runs in a separate Python process, with output grouped in directory order.
Use `./scripts/check --jobs 1` for live test output and interactive debugging.
The check lists failed directories at the end, including any that run no tests or exit without a valid result.

From the repository root, run one test file or all tests in a skill's `tests/` directory. These commands skip skill and eval validation.
Check the test count. Some Python versions report success when the pattern matches no tests.

```bash
python3 -m unittest discover -v -s skills/retro/tests -p test_collection_integrity.py
python3 -m unittest discover -v -s skills/retro/tests -p 'test_*.py'
```

Tests for a skill's own scripts go in `skills/<name>/tests/`. Tests that only check an offline eval simulator go in `skills/<name>/evals/tests/`.
Run the full check before a release, and after changing eval fixtures or `scripts/evals/`.

`scripts/eval` prepares cases but does not invoke a model. Follow its JSON manifest to run subjects, record results, and clean up workspaces.

Keep portfolio cases with their owning skill. Identical prompts share one routing decision.
In `trigger-evals.json`, add `expected_skills` to check the full selection, including `[]` for none.
In `evals.json`, use `with_skills` to list the other guides for a self-contained offline simulation.
Keep private cases in the private checkout. The portfolio manifest describes the run format.
Scoring exits 1 for mismatches, failures or skips and 2 for incomplete, stale or invalid input.

A folder without its own `SKILL.md` groups related skills one level deep; grouped skills keep their own names when installed or exported.
Local installs link to this checkout; SSH installs use `rsync` (required on both machines) and preserve machine-local credentials.
Shared local installs use `~/.agents/skills/` for Codex and [Antigravity App 2.36.0+ and CLI 1.5.16+][antigravity-changelog],
with symlinks in `~/.claude/skills/` for Claude Code.
On macOS, local machine selection uses `LocalHostName` when available so DHCP or VPN hostnames do not change the skills selected.
Remote copies need syncing after source edits. Run `check` for the target host before `apply`; `apply` verifies the installs.
Remote copies preserve file modification times. Checks compare content even when times and sizes match, and ignore directory times.
SSH transfers and checks batch skills by install directory. If a batch differs, rsync's file list suggests which skills to check individually.
The remaining skills still get a separate check. If it finds more changes, every skill in the batch is checked individually.
An apply locks this checkout from selection through verification and pruning. Separate checkouts do not share this lock.
If another sync holds the lock for 60 seconds, the waiting command exits. Check the running sync before retrying.
SSH allows 10 seconds to connect and sends keepalives after 15 seconds of silence, disconnecting after two missed replies.
Rsync stops after 60 seconds without I/O. Rerun a failed apply to finish any remaining work.

- Sync skips `.env`, `.env.*` and `logins.txt` by default. Templates such as `.env.example` and `logins.txt.example` travel with skills.
- A private skill can set `metadata.logins-host` to one SSH alias to copy its top-level `logins.txt` to that host.
  The source must be a regular owner-only file. The destination must be untracked and ignored by Git.
  A missing source leaves the installed copy intact. ZIP exports always exclude login files.
- Use real directories for skill sources. Link repair stops if replacing a directory would discard machine-local credentials.
- Failed verification stops `apply` before pruning. Fix the reported problem and rerun the same command.
- Pruning removes installs of skills this checkout ships or once shipped at paths no longer selected by metadata.
  It preserves unknown entries and `npx skills` installs tracked in `~/.agents/.skill-lock.json`.
- Stale copies holding machine-local credentials are reported as `KEPT`. Remove them by hand.
- `--skill <name>` limits a run to the named skills and skips pruning.

### ChatGPT export

Export one ZIP per selected skill, then upload them using the [ChatGPT skill upload guide][chatgpt-upload]:

```bash
./scripts/sync-skills apply --target chatgpt   # writes Git-ignored .chatgpt/skills/; --output-dir overrides
```

- Use `check --target chatgpt` to compare local ZIPs with source. Neither command uploads or checks installed ChatGPT skills.
- ZIPs exclude `logins.txt`, `.env`, `.env.*` (except `.env.example`), caches, and Git internals. Symlinks are rejected.
- Unselected ZIPs are kept. Use an empty `--output-dir` for a fresh export after changing metadata.

[chatgpt-upload]: https://help.openai.com/en/articles/20001066-skills-in-chatgpt
[antigravity-changelog]: https://antigravity.google/docs/changelog/
