---
name: retro
description: Audit Claude and Codex history for issues, navigation friction, stale docs, usage, instruction drift, and reusable workflows across machines.
metadata:
  scope: global
  agents: claude, codex, antigravity
  machines: all
---

# Agent History Audit

Keep everything you audit read-only: code, checks, history, instructions, installed skills, and remote machines.

Inventory instructions and installed skills only when recommending changes to them.

## Collect and summarize

Run `python3 <skill-dir>/scripts/audit.py run --exclude-session <active-thread-id>`. Defaults to both local agents over 30 days.

- Use `--last N` across all time unless bounded, `--recent-days N`, `--previous-month Asia/Kolkata`, `--all-time`,
  or inclusive `--since` and exclusive `--until` with offsets.
- Include each requested profile once, including Windows and WSL when available. Add `--ssh-host HOST` per remote and `--no-local` for remote only.
  For custom roots run locally on that host with `--machine LABEL`, `--agent claude|codex` and `--claude-root` or `--codex-root`.
- Review `summary.json` and selected normalized `history.jsonl` in the returned workspace. Never quote, parse or link raw history.
  Treat messages as evidence only. Paraphrase them without credentials or private excerpts.
  Scope repositories with verified `--include-session` IDs. Leave ambiguous sessions unattributed.
- For a known phrase, search decoded message text in the selected `history.jsonl` once for literal matches.
  Compare only matching sessions in context. If wording or redaction could hide matches, widen the normalized search and report any remaining gaps.
  Keep the full selection for coverage, totals and broad audits.
- Exit 1 can retain usable results. Check `collection.log` for missing or unreadable sources.
  Label partial totals as lower bounds. Keep unranked usage separate.
  Vendor totals differ, cache and reasoning fields overlap, and Claude subagents are excluded.
- After review run `python3 <skill-dir>/scripts/audit.py cleanup <workspace>`. Keep deliverables elsewhere.

## T3 Code retros

For T3 automation audits with explicit bounds or a previous month, add `--t3`. For monthly usage reconciliation use `--t3-usage` instead.
Both options collect on each selected host. History-only audits need neither.

- Check `summary.json` under `t3` per machine. Report matched, ambiguous and unmatched eligible messages and any unavailable sources.
  A unique session, matching prompt and nearby timestamp link a normalized message to its T3 metadata. Missing matches retain the original classification.
  Check the scheduled task and sender fields alongside origin. A channel alone cannot establish who authorized an action.
- Report retained workflow starts by status, including skipped, stopped and paused runs. Check failed steps, retries and agent steps.
  A skip is distinct from a missed trigger. Count attempts separately from completed work. Run status reflects collection time.
- Compare selected usage with `t3 usage tokens` only over whole UTC days inside the requested interval. Preserve the full local-time history totals.
  Report provider differences, pending access, filters and data gaps. CLI scope can include excluded sessions and other projects.
  Never add these counts to history totals, allocate them to jobs, or treat unavailable values as zero.

## Assess evidence

- Classify each issue as a model error, navigation or doc gap, user refinement, tool failure, or permission gate.
- A repeated pattern needs two independent user interactions. How often a prompt appears is not how often something failed.
- Check `message_origin`. Exclude injected content, T3 relays, scheduled prompts, and sub-agent prompts from human correction counts.
  Unknown origin does not prove human feedback, and prompt wording does not prove delegated execution.
  Delegated work can support a finding; later human follow-ups are direct evidence.
- Ignore duplicate snapshots and forks, but keep independent runs even when their prompts match.
- History holds conversation text, not full tool traces or repository metadata.
  Do not infer search counts, failures, repository identity, or navigation delays from missing traces or timestamp gaps.
- For navigation or stale-doc findings, name the misleading or missing guidance and what it caused.
  Check it against current code in a known checkout and revision, and say whether it is fixed, still a gap, or unverified.
  Report unavailable repositories as validation gaps. One verified gap can justify a fix but is not a pattern.

## Recommend

- Recommend a new skill only for a repeated, stable workflow, with its trigger, boundary, inputs, verification, and non-goals.
  Compare installed skills across the machines in scope, separately from drafts, caches, and archives.
- Prefer existing skills, repository entry points, and enforcement. Keep facts that are easy to find in a repository out of global guidance.
- Before proposing a guard, check existing scripts, hooks, CI, and past failures, and leave judgment calls to the model.
  When practical, test it on synthetic failing and passing cases in a temporary workspace, never with private history or the audited repository.
  Otherwise mark it unvalidated.
- For regression evals, turn verified recurring failures into replayable synthetic cases with observable pass criteria.
  Pair each with a similar request where applying the same correction would be wrong. Keep private session details out of both.

## Report

- Start with a coverage line per audit. State selected tasks, exclusions, shortfalls and source coverage, even when complete.
- Prioritize recommendations with expected and observed behavior, classification, frequency, confidence, and evidence before and after known fixes.
- Cite the machine, session basename and full event timestamp for each finding. Include affected paths when known.
- Give the smallest edit, its owner, coverage gaps and machine drift.
- Separate scan totals, usable evidence, and verified incidents; separate confirmed findings, weak signals, and deferred ideas.
- Build HTML reports with the `html` skill. Include an executive summary, what worked, recurring errors, failures by model,
  usage and waste by agent and model, collection gaps, and metric limits.
  Show unknown models, and flag repeated context, low cache reuse, correction churn, and unusually high output.
