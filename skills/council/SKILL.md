---
name: council
description: Have Opus and Astra independently review code, findings, approaches, or ideas and debate disagreements.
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

- Reviewers must not delegate, create or edit files (even temporary files or tests), draft or post comments, or approve changes.
- Have each return a verdict and findings with IDs, severity and evidence. Label guesses and preferences.

## Code reviews

- Keep the same base and full scope across rounds, including uncommitted work.
- Include the `$audit` checklist, unchanged dependencies, and downstream consumers.
- Ask both reviewers how each required behavior could fail in practice and which changes exceed the request or accepted findings.
- For each proposed test, name the regression, why existing checks miss it and what assertion would catch it.

## Verification

- Verify each finding against source or behavior. Record why you accept, reject or leave it open.
- Keep out-of-scope suggestions as follow-ups.
- On disagreement, ask both reviewers to address the opposing evidence.
- For new changes or important open findings, start another round with the original brief, changes, check results and finding IDs with status.
- Stop if blocked or if disagreement repeats without new evidence. A missing or failed review cannot count as approval.

## Result

Return one report to the caller. List each finding once across all reviewers and rounds, with its status and evidence.
Include each reviewer's model, effort and verdict, the base, scope, rounds, why you stopped, open disagreements, and unapproved changes.
