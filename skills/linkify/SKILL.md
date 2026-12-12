---
name: linkify
description: Use when citing commits, PRs, issues, Jira tickets, or lines in a PR diff.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

Link the short ID or `file:line`. Leave uncertain targets plain.
Use the repository's web URL from its Git remote. Resolve SSH host aliases locally. For fork PRs, use the destination repository.

| Provider | Commit | PR | Issue or ticket |
| --- | --- | --- | --- |
| GitHub | `/commit/<sha>` | `/pull/<id>` | `/issues/<id>` |
| Bitbucket Cloud | `/commits/<sha>` | `/pull-requests/<id>` | |
| Jira | | | `<jira-site>/browse/<key>` |

## Bitbucket Cloud PR links

Append `#comment-thread-<id>` to the PR URL for a comment. For diff lines, choose the suffix by where the link will be read.

- In T3 Code replies, append `/diff#diff-<sha256>R53` for new line 53. Use `L53` for the old side or `R53-R57` for a range.
  Use the lowercase SHA-256 hex digest of the repo-relative path without a leading `./` or trailing newline.
- Everywhere else, including browser links and drafts for posting, append `/diff#L<repo-relative-path>T53` for new line 53.
