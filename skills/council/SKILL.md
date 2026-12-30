---
name: council
description: Use for every request for a council or independent Opus and Astra verdicts, including council reviews with conditional PR approval.
metadata:
    scope: t3code
    agents: claude, codex, antigravity
    machines: all
---

# Council

Never make fixes. Share only progress or blockers until verification and all rounds finish.

## Independent reviews

Start fresh Opus and Astra reviewers together via `delegate_task` at `xhigh`, even if you're one of them.
Keep them independent until both finish each round.
Check each model and effort against the live catalog and returned selection. Report unavailable reviewers without substituting.

Give both the same goal, scope, exclusions and original evidence. Separate baseline failures, regressions and unverified claims.
Require a verdict tied to finding IDs or missing evidence. Include severity and evidence per finding. Label guesses and preferences.

All reviewers must work read-only. No delegation, file creation or edits (including temporary files and tests), comment drafts, posts or approvals.

### Code

- Keep the same base and full scope across rounds, including uncommitted work, unchanged dependencies and downstream consumers.
- Include the `$audit` checklist. Ask how each required behavior could fail in practice and what exceeds the request or accepted fixes.
- Ask each reviewer to trace suspected regressions from a real caller or supported entry point with the same input before and after the change.
  Identify the observable difference and the contract it breaks. Distinguish regressions from intended changes and pre-existing failures.
  Look for evidence against the claim. Check whether a guard rules out the input or a test exercises that path and asserts the disputed outcome.
  If the comparison is incomplete, say what is missing. Assess unmet requirements for new behavior even when there is no prior implementation.
- Ask both reviewers to flag added tests that duplicate coverage or pass despite a regression.
  Accept proof of narrow fixes or UI polish without permanent tests unless a specific risk warrants one.
  For each proposed test, name the regression, why current checks miss it and the assertion that catches it.

## Verification

- While reviewers work, run authorized, independent checks that leave the reviewed state unchanged.
  Send independent fixes to both reviewers together. Keep the full scope for each. Serialize conflicting checks.
  Collect results before the verdict. After fixes, rerun affected checks on the new revision.
- Verify each finding against source or behavior as it arrives. Record why you accept, reject or leave it open. Keep out-of-scope suggestions as follow-ups.
- Once both reviews arrive, have each reviewer address opposing evidence on material disagreements within the same round.
- Start another round only for changes or evidence that could affect the verdict, or for the fresh review below.
  Give both reviewers the original brief, changes, check results and finding IDs with status.
- Use a fresh pair for a normal re-review. For interim feedback during an ongoing revision, reuse both threads via `t3_thread_send`
  when the user wants continuity and the host permits it. If either thread is unavailable, start fresh.
- Interim feedback is advisory. Before a final verdict or PR write, have a fresh independent pair review the full revision.
  This includes splits and partial fixes. Debate within a fresh round does not require another pair.
- Otherwise stop after verification and any escalation. A confirmed blocker alone needs no new round.
  Stop if blocked or waiting for a decision or unavailable evidence.

### Scored reviews

For a requested scoring loop, pause after 10 consecutive rounds without a new best on the same rubric, including ties.
Show the score history and wait for direction. Reset the count on improvement, a rubric change or explicit resumption.
Scores never override findings or authorize approval.

### Escalation

If Opus and Astra still disagree on severity or verdict after debate, consult Fable once per review via `delegate_task` at `high` in the same round.
Respect reviewer limits. Skip preferences, wording disputes and questions requiring unavailable evidence.

Give Fable only the disputed questions and relevant evidence from both sides, without identities or verdicts.
Request an independent assessment with evidence for each. Verify it against source or behavior. Decide by evidence, never by vote.
If Fable is unavailable or disagreement persists, report what remains open.

## Result

For code, request changes for verified blockers. Otherwise report Inconclusive if missing evidence or disagreement prevents a reliable verdict.
Approve only with sufficient evidence and no blockers. Missing, failed or inconclusive reviews never count as approval.

When another skill calls `$council`, supply the verdict, findings with status and evidence, open disagreements and verification gaps.
Use only that skill's response format.

### Standalone report

- Lead with **🟢 Approve**, **🔴 Request changes** or **🟡 Inconclusive** and why. For ideas and approaches, lead with a recommendation.
- Show `Opus (xhigh) · Approve | Astra (xhigh) · Inconclusive` using actual verdicts. Use a compact table only for multiple documented rounds.
  Include each model, effort and verdict by round. Mark missing results.
- Under **Findings**, list each issue once, highest severity first, with ID, severity, status and linked evidence via `$linkify`.
  Report Fable's effort and assessment alongside the disputed item.
- Flag open disagreements, missing evidence and unapproved changes. Include **Next step** only when needed, naming the check that would settle a gap.
- Close with scope, base if applicable, recorded round count (or unknown) and stopping reason.
