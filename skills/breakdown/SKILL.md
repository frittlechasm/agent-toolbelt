---
name: breakdown
description: Show a pull request's goal and outcomes in a short video or diagram. Skip review-only requests, standalone flowcharts and HTML code walkthroughs.
metadata:
    scope: global
    agents: all
    machines: all
---

# PR Breakdown

Return only the visual and compact links to the relevant diff lines.

- Compare the author's stated goal in the PR or linked issue with the diff. Label inferred intent and show any gaps.
- Group by outcome. Show the same example before and after with short, plain labels.
- For sequences or state changes, prefer a short MP4. Reveal each step in place and verify the video plays.
- For simple comparisons or when video is unavailable, use one diagram. In text-only clients, use aligned labels and arrows.
