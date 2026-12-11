---
name: council
description: Have Opus and Astra independently review code, findings, approaches, or ideas and debate disagreements.
metadata:
    scope: t3code
    agents: claude, codex, antigravity
    machines: all
---

# Council

Never make fixes. Until verification and all rounds finish, share only review progress or what prevents the review from continuing.

## Reviewers

Start Opus and Astra together with `delegate_task` at `xhigh`, even if you are one of them.
Verify both models and effort settings. Report unavailable reviewers without substituting.

Give both the same brief and original test output, screenshots, or clips. Keep reviews independent until both finish each round.

## Reviewer brief

- Do not create or edit files, even temporary files or tests.
- Send the coordinator your verdict and findings with IDs, severity, and evidence. Label guesses and preferences.
- Never draft or post comments or approve changes.

## Code reviews

- Keep the same base and full scope across rounds, including uncommitted work.
- Include the [audit](../audit/SKILL.md) checklist, unchanged dependencies, and downstream consumers.
- For each rule the change must preserve, ask both reviewers how a realistic case could break it.
- Ask them to flag changes beyond the request or accepted findings.

## Verification

- Verify each finding against the source or observed behavior. Record why you accept, reject, or leave it open.
- Keep out-of-scope suggestions as follow-ups.
- On disagreement, ask both reviewers to address the opposing evidence.
- Run another round for new changes or important open findings. Resend the brief, changes, check results, and findings with IDs and status.
- Stop if blocked or if disagreement repeats without new evidence. A missing or failed review cannot count as approval.

## Result

Return one report to the caller. List each finding once across all reviewers and rounds, with its status and evidence.
Include each reviewer's model, effort and verdict, the base, scope, rounds, why you stopped, open disagreements, and unapproved changes.
