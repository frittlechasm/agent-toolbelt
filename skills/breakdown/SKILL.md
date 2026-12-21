---
name: breakdown
description: Show PR, ticket or issue outcomes in a diagram or video. Skip review-only requests, HTML code walkthroughs and drawing or animating a process flow.
metadata:
    scope: global
    agents: all
    machines: all
---

# Breakdown

Show who is affected, what happens in one concrete example and why the difference matters. Group by outcome, not file or comment order.
If the user asks to map a specific process and its branches, use `flowchart` when available, even when a PR supplies the context.

## Establish the facts

- For a PR, compare the stated goal and any linked requirements with the actual diff. Trace the affected paths to their observable results.
  Show the same input before and after. Make any gap between intent and implementation visible.
- For a ticket or issue, use the description, acceptance criteria, relevant discussion and attachments. No diff is required.
  For bugs, show reported versus expected behavior. For requests, show the proposal and compare with current behavior when known.
  Separate hypotheses and open questions from facts. Do not infer exclusive permissions or extend them to other actions.
- Show which requirements the diff covers. Mark coverage outside a partial diff as unknown. Neither ticket status nor a linked PR proves deployment.
- Label inferred intent and illustrative data. If a source is missing, use what is supported and flag the gap. Never invent a cause, result or source link.

## Choose the visual

Honor the requested format. Otherwise choose the simplest visual that explains the difference at a glance or in one viewing.

- Use one diagram when readers need to compare. Align matching elements and highlight the decisive difference, such as an extra row in a filtered export.
- For UI changes, prefer annotated screenshots or a short recording of the interaction when available. Label reconstructions as illustrations.
- Prefer a short MP4 when order matters, such as a retry, race or handoff. Follow one request through the sequence.
  Keep actors in place, reveal each event where it happens and hold the final outcome long enough to compare. Make it understandable on mute.
- If video is unavailable, use numbered frames in a single diagram. Disclose any unavailable requested format.
- In text-only clients, put the takeaway, aligned labels, arrows and exceptions inside one plain-text diagram. Only source links go outside it.

## Deliver

- Lead the visual with the takeaway. Use short labels next to the evidence. Pair color with text or shape. Redact sensitive data before rendering.
- Check the rendered result at the intended viewing size. For video, verify playback and inspect the key transitions and final frame.
  Fix clipped labels, ambiguous paths or rushed captions. Check the example and every outcome against the sources.
- Return the visual once, followed only by compact source links or file locations. Keep explanations in the visual.
  Omit verification logs, production notes and review verdicts unless requested.
