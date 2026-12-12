---
name: linkify
description: Use when citing commits, PRs, PR comments or replies, issues, Jira tickets, or lines in a PR diff.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

Link the short ID or `file:line`. Leave uncertain targets plain.
Use the repository's web URL from its Git remote. Resolve SSH host aliases locally.
For fork PRs, use the destination repository.

| Provider | Commit | PR | Issue or ticket |
| --- | --- | --- | --- |
| GitHub | `/commit/<sha>` | `/pull/<id>` | `/issues/<id>` |
| Bitbucket Cloud | `/commits/<sha>` | `/pull-requests/<id>` | |
| Jira | | | `<jira-site>/browse/<key>` |

## Bitbucket Cloud PR links

Start with the PR URL without a trailing slash.

- For a comment or reply, prefer its own `links.html.href`. Otherwise append `/_/diff#comment-<id>` with that item's ID.
- In T3 Code chat, append `/diff#diff-<sha256>R53` for new line 53. Replace `R53` with `L53` for the old side or `R53-R57` for a range.
  Hash the repo-relative path without a leading `./` or trailing newline. Use lowercase SHA-256 hex.
- For a browser or text to post, append `/diff#L<repo-relative-path>T53` for new line 53. Use `F53` for old line 53.
