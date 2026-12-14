# Architecture diagrams

## Visual system

- Default to neutral. Read [illustrated.md](illustrated.md) only for a requested or supplied illustrated style.
- Arrange components by request path, dependency direction, or supplied layers. Do not use flowchart shapes for components.
- Add only supplied regions, trust zones, clusters, or ownership boundaries. Do not invent components for visual balance.

## Plan the layout

1. Inventory the supplied boundaries, nodes, relationships, and connector labels.
2. Choose the reading direction, semantic lanes, and a small set of size and spacing tokens. Reuse them unless content needs a variation.
3. After `document.fonts.ready`, measure labels in the final font. Plan each node's full footprint: icon or card, name, secondary label, and annotations.
4. Set explicit boxes for every boundary around those footprints, and reserve annotation lanes and connector corridors before routing.
5. Align related nodes on shared axes when that gives straight, collision-free connectors.
6. Paint in order: canvas and grid, translucent boundary fills, boundary strokes, connectors, opaque nodes and icons, then labels.

## Sizing

Lay out in SVG user units first; scaling cannot fix crowded geometry.
Convert with `scale = rendered width / viewBox width` and `source value = rendered target / scale`.

| Rendered requirement | Value |
| --- | ---: |
| Representative desktop content width | 1360–1600 CSS px |
| Gap between sibling boundaries, edge to edge | at least 64px |
| Gap between complete sibling node footprints | at least 40px |
| Inset of nested boundaries and node footprints from the parent border | at least 32px |
| Busy annotation lane | label height + 12px vertical clearance |
| Parallel tracks | at least 16px; prefer 24px when labelled or busy |
| Component name | at least 14px |
| Secondary, connector, and boundary labels | at least 12px |
| Connector stroke | 1.25–1.5px; 1.5px in illustrated mode |

- Treat container gaps as routing gutters. Keep labels, bends, and parallel tracks out of a gutter unless it was sized for them.
- Give each busy connector family an annotation lane. If a corridor cannot hold its tracks, use one unmarked trunk with separate terminal branches.
- If anything does not fit, expand the geometry, boundaries, and viewBox. Never shrink type, nodes, spacing, or the diagram below these values.
- Minimum readable width = `viewBox width × minimum rendered label size ÷ smallest SVG label font size`.
  Choose the natural width after layout; it must meet that floor and may exceed 1600px.
- As geometry grows, keep text, cards, icons, and spacing proportional and still at their rendered targets.
- Let wide maps scroll within a labelled wrapper (`overflow-x:auto`). Set the block SVG's width to its natural width,
  `min-width:100%`, `max-width:none` and `height:auto`. Preserve reading order.

## Boundaries

- Outer region: solid stroke. Nested boundaries: broken stroke, `stroke-dasharray="8 6"` by default,
  or `"1 7"` with `stroke-linecap="round"` only when the user asks for dotted.
- Use even internal padding and keep legends outside boundaries.
- Draw translucent fills separately from fully opaque strokes and titles. Apply transparency to the fill, never the boundary group.
- Put each title on its boundary's top border by masking only the stroke behind it, so the grid and parent fill stay visible. Never use an opaque title plate.
- After `document.fonts.ready`, size each mask with `getComputedTextLength()` on the final font, weight, and `letter-spacing`,
  plus about 16 rendered px of total horizontal padding converted to user units.
- Keep the mask on the straight part of a rounded border. If it reaches a corner, widen the boundary, reduce letter spacing, or shorten the title.

## Connectors

- Use restrained neutral-slate lines for runtime and data relationships, and dash patterns for identity, provisioning, build, and deployment.
  Reserve saturated color for relationships that need it.
- Use thin strokes and small arrowheads defined with `markerUnits="userSpaceOnUse"`, with the reference point at the tip and one arrowhead at the target end.

### Routing

- Route horizontally and vertically: a straight aligned segment if possible, otherwise the shortest clear path with the fewest bends.
  Use diagonals only when the requested notation requires them.
- Never cross an icon or arrowhead. If an icon's label blocks the route below it, end on that label when it belongs to the source or target;
  otherwise use a side port.
- A connector may end on a label owned by its source or target, or on a supplied region boundary.
  Describe either exception in `<desc>`, and do not redirect it to an unrelated card.
- For fan-out, draw one unmarked trunk once and one arrowed branch per target. Never draw a segment twice, including coincident same-direction paths.
- Do not place tracks 5–10 rendered px apart; realign or reorder nodes instead.
- Give reverse-direction relationships separate visible routes or an explicit bidirectional encoding.
- A routed connector ending on a card edge needs a straight, perpendicular final segment of at least 24 rendered px.
  Do not add bends to direct connectors or node-label targets.
- A connector starting below a boundary title runs horizontally inside the region first, then crosses the boundary away from the title.
- Stop arrowheads that target a boundary 6–8 rendered px outside its stroke.

### Labels

- Put labels beside clear straight segments, fully on one side of the stroke. Never center them on a path.
- Keep connector labels at least 8 rendered px from boundary strokes. Give boundary-crossing labels their own annotation lanes,
  and never straddle, mask, or interrupt a boundary for a label.
- Never hide a collision with `textLength`, an opaque plate, text stroke, `text-shadow`, a filter, or a decorative knockout.
  If a label does not fit, shorten it without changing its meaning, move it into a related region with `text-anchor="start"` or `"end"`, or make room.

### Knockouts

- When a connector legitimately passes behind a node, title, or label, use one shared mask on the connector layer.
  It removes only the hidden segment, padded 4–6 rendered px, and keeps the canvas and fill visible.
- Never mask arrowheads or boundary strokes; a boundary's only gap is its measured title gap. Remove unused masks.

## Type and color

Use JetBrains Mono for all SVG text, set on the SVG root as `"JetBrains Mono", ui-monospace, monospace`. Its stylesheet is the only external one:

```html
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&amp;display=swap" rel="stylesheet">
```

- Use the document background or `#0a0a0a`, with no decorative card around the diagram. Default to one neutral node style.
- Add color only as a consistent encoding of a supplied category, path, or state.
  For failure and rollback paths, use amber `#fbbf24` with text or line style, a matching arrowhead, and short labels.
- Without a meaningful encoding, avoid icons, status dots, gradients, shadows, animation, decorative cards, summary panels, and legends.
- Normal text, including boundary titles, needs at least 4.5:1 contrast against its composited background; meaningful shapes and lines need 3:1.
- For themes other than near-black, keep those contrast ratios and this category mapping:

| Category | Accent | Color |
| --- | --- | --- |
| Services | Emerald | `#34d399` |
| Data stores | Violet | `#a78bfa` |
| External systems | Slate | `#94a3b8` |
| Security components | Rose | `#fb7185` |
| Message brokers | Orange | `#fb923c` |

## Accessibility and embedding

- Give the SVG `role="img"` and concise `<title>` and `<desc>` joined by `aria-labelledby`. Do not repeat the full description nearby.
- Trim the viewBox to the drawing plus a small even margin.
- Make the scroller keyboard-focusable with a visible focus style only while it overflows; a wrapper-local `ResizeObserver` may manage this.
  The page itself must not scroll horizontally.
- Keep JavaScript wrapper-local and limited to these mechanics and, when requested, playback from [motion.md](motion.md).

## Browser QA

For [measure.js](../scripts/measure.js), mark each full footprint `g[data-node]`, border `rect[data-region]`, name `text[data-name]`
and connector label `text[data-link]`. Set `data-parent` on nested nodes and borders to the parent border ID.
On each connector set `data-to` to the target rect or text ID (empty for trunks).

At desktop and 320–390px, run the file in the page, e.g. `await page.evaluate(source + '("svg.architecture-diagram", false)')`.
Read `source` from disk in the runner. Pass your selector and illustrated boolean.
Keep it out of the deliverable. Confirm element counts against the source. It measures CSS pixels, treating masks and dashes as continuous.
Check duplicate IDs, page overflow and scroller sizing/focus. Endpoint error measures deviation from the edge (7px outside for regions), tolerance 1px.

Manually verify source coverage, routes including duplicate segments, trunks and reverse paths, title gaps, corners, icons, contrast and host behavior.
Check text against strokes, own icons and arrowheads, including masked crossings. Record each marker tip and direction against the final segment.
Check console errors and CSS/JS scope.

Report a QA table outside the diagram. Per check and viewport include scale, threshold, observed values, element/pair and collision counts and outcome.
Report link/border intersections and 8px violations separately. Mark missing coverage `unchecked` or explain `N/A`. Never infer a pass.
Fix failures and remeasure both widths.
