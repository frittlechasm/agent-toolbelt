---
name: council
description: Use for every request for a council or independent Opus and Astra verdicts, including council reviews with conditional PR approval.
metadata:
    scope: t3code
    agents: claude, codex, antigravity
    machines: all
---

# Council

Never make fixes. Share only progress or blockers until all rounds and verification finish.

## Reviewers

Start Opus and Astra together with `delegate_task` at `xhigh`, even if you are one of them.
Verify both models and effort settings. Report unavailable reviewers without substituting.
Keep reviews independent until both finish each round.

## Reviewer brief

Give both reviewers the same goal, scope, exclusions and original evidence (test output, screenshots or clips).
Separate known baseline failures from regressions. Flag what remains unverified.

- Reviewers must not delegate, create or edit files (even temporary files or tests), draft or post comments, or submit PR approvals.
- Have each return a verdict and findings with IDs, severity and evidence. Label guesses and preferences.

## Code reviews

- Keep the same base and full scope across rounds, including uncommitted work.
- Include the `$audit` checklist, unchanged dependencies, and downstream consumers.
- Ask both reviewers how each required behavior could fail in practice and which changes exceed the request or accepted findings.
- Ask both reviewers to flag added tests that duplicate coverage or would pass even if the behavior broke.
- Accept proof of a narrow fix or UI polish without a permanent test unless a specific regression risk warrants one.
- For each proposed test, name the regression, why existing checks miss it and what assertion would catch it.

Ask each reviewer to tie their code verdict to the decisive finding IDs or missing evidence.

- **Request changes** if a verified blocker remains.
- **Inconclusive** if no blocker is confirmed but missing evidence prevents a reliable decision.
- **Approve** if the evidence is sufficient and no blockers remain.

## Verification

- Verify findings against source or behavior as each review arrives. Record why you accept, reject or leave each finding open.
- Keep out-of-scope suggestions as follow-ups.
- Once both reviews are in, have each reviewer address opposing evidence on material disagreements in the same round.
- Start a fresh round if the material changed or new evidence could change a verdict.
  Give both reviewers the original brief, changes, check results and finding IDs with status.
- Stop after verification if nothing changed. A confirmed blocker alone does not warrant another round.
- Stop if blocked, if progress requires a decision or unavailable evidence, or if disagreement repeats without new evidence.

## Result

Return one report. Let the calling skill format the user-facing reply.

- Lead with **🟢 Approve**, **🔴 Request changes** or **🟡 Inconclusive** and why. For ideas and approaches, lead with a recommendation.
  Never count a missing, failed or inconclusive review as approval.
- Show verdicts on one line like `Opus (xhigh) · Approve | Astra (xhigh) · Inconclusive`.
  Use a compact table only for multiple documented rounds. Show each model, effort and verdict by round. Mark missing results.
- Under **Findings**, list each issue once, highest severity first. Give ID, severity, status and evidence. Use `$linkify` for references.
- Flag open disagreements, missing evidence and unapproved changes. Add **Next step** only when action is needed.
- Close with scope, base if applicable, round count and stopping reason. Use only recorded round numbers. Say when the count is unknown.
