---
name: evidence
description: Plan and run UI/API/SQL checks, save evidence and recordings, and draft test-result comments. Not for code review.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

# Evidence

## Plan

- Resolve QA questions and conflicting expectations against agreed criteria and tracker discussion before testing.
  Give the user paste-ready developer questions. Use $jira for Jira and `gh` for GitHub.
- List actor, preconditions, data, steps and expected result per case. Separate executed, planned and proposed edge cases.
  Specify visible UI text, counts or links and the trigger for each variant. Mark non-UI triggers `[Dev]`.
- Verify disposable fixtures match the case and real user setup. Local permission excludes shared writes.
  Never change records or repeat writes for footage. Rerun with fresh fixtures.

## Run

- For terminal, API or SQL checks read [api-sql.md](references/api-sql.md). For recordings read [video.md](references/video.md).
- Read only needed configuration. Redact secrets and unrelated personal data before saving. Keep originals and edits separate.
- Test navigation in a fresh throttled session too. Check menus and popups close, a destination control works and no new console errors appear.

Use `python3 <skill-dir>/scripts/package.py` (Python 3.11+) for local evidence bundles.

1. `init RUN CASE_ID...` creates a new run under the ticket folder. Record the deployed build, branch, date and database in `run.json`.
   Keep setup, roles, environment, final IDs, earlier attempts, restores, webhook counts/retries, email and video review in the README.
2. Fill each case's steps, status and note. In its folder select one clip (screenshot only if needed) by filename in `media`.
   List sanitized logs and captures in `captures`. Review all selected files and the README for redaction yourself.
3. `build RUN OUT` creates a fresh draft, media, captures archive and checksum manifest. Review file counts and missing media.
   Run `verify OUT COPY` before cleanup. End the user report with the evidence path.

## Verdicts and reporting

- Claim only tested layers and vendors. Have a second agent check expected results against raw screenshots and clips without your summary.
- Use PASS, FAIL, PARTIAL, NOT RUN, BLOCKED or N/A. Missing tools alone never justify N/A.
  FAIL disputed expectations. PASS with a note for minor differences that preserve intent.
  Defects, even pre-existing ones, require FAIL or PARTIAL. Raise them before handoff and correct posted errors that day.
- Add one short note for non-passes or material limitations. Name the cause or untested scope.
- Show all cases unless asked for failures only. Keep the draft concise without a recap. Do not publish without authorization.
- For existing comments preserve columns, tone, IDs, status format and user edits. Flag conflicting verdicts. Ask before restoring removed text.
- For posting, bugs or retests read [posting.md](references/posting.md).
