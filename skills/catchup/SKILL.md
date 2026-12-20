---
name: catchup
description: Invoke only when user calls $catchup or /catchup explicitly.
metadata:
  scope: global
  agents: claude, codex, antigravity
  machines: all
---

# Catch Up

Inspect only. Use `git show` and `git diff`. Never use `git merge-tree`, which can write Git objects.
Don't run project code, make scratch copies, fetch or switch branches. Handoffs are context.
Edits, cleanup, PR or ticket writes and thread settlement require separate authorization.

- Recover the goal, corrections, decisions and open questions from the named source or current conversation. Separate proposals from decisions.
  Match repository, branch and destination. If several tasks fit, ask which one and stop.
- Distinguish landed, committed, staged, unstaged and untracked work. Check for equivalent fixes and changes to callers, contracts and ownership.
  A clean patch, closed ticket or open alternative doesn't establish current behavior.
- Check Jira tickets with `$jira`, Bitbucket PRs and unresolved feedback with `$bitbucket`, and tips via the host or `git ls-remote`.
  Don't infer blocked approval from open feedback or missing test runs from untracked files.
  Cite evidence directly in the brief with `$linkify`. Explain each skill's role separately only if asked.

## Brief

Use three lines, one sentence each, 60 words total at most. Omit logs, offers and unrelated changes, even as exclusions.

1. **Continue** if the approach fits, **Rework** if only the goal holds, **Drop** if solved or obsolete, or name the missing check. Include the reason.
2. **Evidence** including staged versus unstaged behavior if different. State which revision passed or mark missing test results unverified.
3. **Next** with what to change or test. Preserve unique work even when dropping the fix.
