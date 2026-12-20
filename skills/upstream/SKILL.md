---
name: upstream
description: Invoke only when user calls $upstream or /upstream explicitly.
metadata:
  scope: global
  agents: claude, codex, antigravity
  machines: all
disable-model-invocation: true
---

# Sync Upstream

Keep every commit and the user's working state. Stop whenever you cannot show that a step is safe.

## Inspect

- Record the current branch so you can return to it.
- Run `git status`, `git stash list`, and `git remote -v`. Stop on a detached HEAD or any Git operation in progress.
  Continue or abort the operation Git reports; never replace a rebase with a cherry-pick or rebuild missing state by hand.
- Find the GitHub parent and its default branch with `gh repo view`. Add `upstream` if missing; stop if it points elsewhere.
- Fetch `origin` and `upstream` with pruning.
- Record each origin branch's full SHA from `git ls-remote --refs origin 'refs/heads/*'`.
  Use an empty expected SHA only for a branch absent from a successful listing. Stop if a tip needed for verification is unavailable locally.
- For each local feature branch (all except the base and `dev`), record its original tip.
  If it exists on origin, require `git merge-base --is-ancestor <origin-sha> <original-tip>` before changing any branch.
  If it fails, show both sides with `git log --left-right --oneline <original-tip>...<origin-sha>` and stop.
- Pin each feature and `dev` lease to its recorded origin SHA, even if a background fetch moves the tracking ref. Never use bare `--force`.
- If dirty, record the staged and unstaged changes, stash with `git stash push -u`, and save the new stash's SHA.

## Update the base branch

Check out the parent's default branch, then:

```bash
git merge upstream/<base> --ff-only
git push origin <base>
```

If it cannot fast-forward, show both sides with `git log --oneline <base>..upstream/<base>` and `git log --oneline upstream/<base>..<base>`, then stop.
Never reset, force-merge, rebase, or force-push the base branch.

## Rebase feature branches

For each feature branch:

```bash
git checkout <branch>
git rebase <base>
```

- Before resolving a conflict, read `PATCH.md` or `docs/PATCH.md` and `docs/branch-<branch>.md` when present,
  or `git log <base>..<branch> --oneline` when there is no guidance. Keep upstream behavior and the branch's intent.
- After resolving, stage the files and run `git rebase --continue`.
- If resolution is unsafe, run `git rebase --abort`, mark the branch skipped, and continue from the base branch.
- If rebase metadata is missing or corrupt, stop.
- After a successful rebase, inspect `git range-diff <base> <original-tip> HEAD`.
  Account for changed or dropped patches and check merge resolutions separately. Stop if any work is unaccounted for.
- Push with `git push --force-with-lease=refs/heads/<branch>:<origin-sha> origin refs/heads/<branch>:refs/heads/<branch>`.
  Keep the trailing colon for an absent branch so a concurrent creation rejects the push.

## Rebuild dev

- Check local `dev` and the recorded origin `dev` SHA independently against the base and features being merged.
  - Compare non-merge patches with `git cherry` or `git log --cherry-pick`.
  - Inspect prior two-parent merges with `git show --remerge-diff <merge>` for edits made only during integration.
    Check other merges separately. An empty patch list alone doesn't prove a rebuild is safe.
  - If any change is unique or unaccounted for, show it and stop before replacing either `dev` tip.
- Only after that check passes, recreate `dev`:

    ```bash
    git checkout <base>
    git branch -D dev 2>/dev/null || true
    git checkout -b dev
    ```

- Merge each rebased feature branch with `--no-ff`. If guidance says one branch is a strict superset of another, merge the subset first.
- On a merge conflict, read the same guidance files, then stage and `git commit`, or run `git merge --abort` when resolution is unsafe.
- Push with `git push --force-with-lease=refs/heads/dev:<origin-dev-sha> origin refs/heads/dev:refs/heads/dev`.

## Rejected push

- Stop the sync. Report the rejection and preserve the local and remote tips. Never retry with a refreshed lease.
- For recovery, recommend reconciling on a separate branch in a clean worktree. Never suggest resetting the rebased branch.
  Verify the remote tip, unpublished commits and conflict resolutions are preserved before starting a fresh sync.

## Restore and report

- Even after a rejected push, return to the starting branch and restore any recorded stash with `git stash apply --index <stash-sha>`.
  Verify staged, unstaged and untracked changes before dropping only the matching stash. On conflict or mismatch, keep it and report what needs recovery.
- Do not add AI attribution trailers to any commit.
- Report each branch, skipped work, push failures, and the actual output of `git log --oneline --graph dev | head -30`.
- For each skipped rebase or dev merge, explain why it was unsafe and the smallest next step before it can be integrated or pushed.
