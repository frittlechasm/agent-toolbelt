---
name: linkify
description: Use when citing commits, PRs, PR comments or replies, issues, Jira tickets, or lines in a PR diff.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

Link only the short ID or `file:line` (for example, `PR [#42](…)`). Leave uncertain targets plain.
Use the relevant Git remote or Jira site. Resolve SSH aliases locally and omit credentials from web URLs.
Use the destination repository for a fork PR. Keep issues and commits in the repository they belong to.
Prefer a comment or reply's own web link. A GitHub comment ID alone does not identify the comment type.

| Provider | Commit | PR | Issue or ticket |
| --- | --- | --- | --- |
| GitHub | `/commit/<sha>` | `/pull/<id>` | `/issues/<id>` |
| Bitbucket Cloud | `/commits/<sha>` | `/pull-requests/<id>` | |
| Jira | | | `<jira-site>/browse/<key>` |

## Bitbucket Cloud PR links

Start with the PR URL without a trailing slash. For diff links, strip a leading `./` from the repository path.

- For a comment or reply, prefer its own `links.html.href`. Otherwise append `/_/diff#comment-<id>` with that item's ID.
- In T3 Code chat, append `/diff#diff-<sha256>R53` for new line 53. Replace `R53` with `L53` for the old side or `R53-R57` for a range.
  Hash the repo-relative path without a trailing newline. Use lowercase SHA-256 hex.
- For a browser or text to post, append `/diff#L<repo-relative-path>T53` for new line 53. Use `F53` for old line 53.
