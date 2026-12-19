---
name: bitbucket
description: Use only for read-only interactions with a specific Bitbucket Cloud PR.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

# Bitbucket PRs

## Fetch

Use the supplied URL. For a bare number, infer it from a single `bitbucket.org` remote or ask for the URL.

```bash
python <skill-dir>/scripts/fetch_pr.py "<pr-url>"
```

- Reuse the returned directory for the same snapshot. Add `--refresh` for re-reviews, reported changes or current discussion, even within a session.
  PR metadata can miss comment edits and resolutions.
- Prefer targeted live reads immediately before approval or resolution and to confirm each resolution.
  Otherwise use `--refresh` and reread the files. Report failures without falling back to cache.
  Compare PR state, both commits, destination branch and relevant threads (root and replies) with the review. Flag changes.

## Inspect

- Start with `summary.md` and any prior local `review-summary.md`. Check `manifest.json` for identity and freshness.
- Use `resolved` in `comments.json` because `resolution` can be `{}`. See `comments.raw.json` for omitted fields.
- Verify local evidence against the recorded source and destination. If the checkout differs, inspect those commits without switching branches.
- Check parents and merge base for merge claims. Verify migration deployment history before claiming immutability or checksum breakage.
- On re-review, recheck prior findings against current revisions. Separate new defects from existing threads and verified fixes.

## Record the review

Only after completion, atomically replace `review-summary.md` in the bundle directory outside the repository.

- Use the reviewed snapshot even after a refresh. In YAML frontmatter, include `reviewed_at` (UTC ISO 8601),
  `source_commit`, `destination_branch`, `destination_commit`, `pr_updated_on` and `comment_count`.
- Keep the current assessment, open findings with stable IDs, a short section for verified fixes and one history table row per completed review.
