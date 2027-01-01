---
name: html
description: Create or edit standalone HTML documents when requested by the user or required by another skill. Not for websites or product UI.
metadata:
    scope: global
    agents: all
    machines: all
---

# HTML Document

Create one self-contained `.html` file for document-style reading, with external dependencies only when permitted.
Follow any supplied template, brand, or design system; otherwise use the default in `references/design.md`.

## Content

- Keep the supplied content and its meaning. Do not invent facts, examples, or domain details; ask for required content you cannot find.
- Use the smallest semantic structure that works. Keep short alternatives and comparisons visible; do not hide content or add controls for looks.
- Embed diagrams from the matching skill: `flowchart` for process flows, `topology` for system architecture
  (never a generic process flow in its place), and `erd` for database relationships.
- Add copy controls only for an explicit copy or spreadsheet transfer request. Reusable commands and prompts alone stay plain code.
- Read `references/interactions.md` for requested interactions. Add only the JavaScript they need.
- Read `references/tables.md` for data tables or spreadsheet transfer. Skip it for prose comparisons or layout grids.

## Layout

- Set `<meta name="viewport" content="width=device-width, initial-scale=1">` and keep the page readable at 320px without horizontal page scrolling.
- Leave at least 16px on both sides of flowing content by default. Apply the spacing once around the whole document, including the header and footer.
- Drive multi-column reflow from container width, give grid and flex children `min-width: 0`, and wrap code.
- Give only irreducibly wide content its own labelled horizontal scroller, focusable with a visible focus style only while it overflows.

## Print

- For requested print or PDF output of a flowing document, add print styles with a light high-contrast palette, sensible margins,
  hidden controls, and break avoidance for compact groups. Let the browser paginate.
- Use fixed pages only when page-perfect pages are explicitly requested: exact page containers for the paper size, `@page`, and explicit breaks.
  At narrow widths, scale each page inside its wrapper instead of reflowing it. Check every page for overflow.
- Before delivering print output, check print preview for paper size, page count, margins, breaks, contrast, clipping, and hidden controls.

## Verify

- Render at 320px, 390px, and desktop widths. At both phone widths, check the gaps on both sides of the content as well as horizontal overflow.
- Check hierarchy, readability, clipping, semantics, and requested interactions.
- Remove anything that adds no information or needed behavior; prefer fewer boxes, borders, controls, and hidden views. Re-render after changes.
