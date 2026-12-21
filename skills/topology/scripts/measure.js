// Evaluate as a function in the rendered page. All distances below are CSS pixels.
(async (selector = "svg.architecture-diagram", illustrated = false) => {
  await document.fonts.ready;
  const matches = document.querySelectorAll(selector);
  if (matches.length !== 1 || !(matches[0] instanceof SVGSVGElement)) {
    return {unchecked: "Select exactly one rendered SVG"};
  }
  const svg = matches[0];
  const all = query => [...svg.querySelectorAll(query)].filter(el => !el.closest("defs, mask, marker, symbol, clipPath"));
  const regions = all("[data-region]");
  const nodes = all("[data-node]");
  const labels = all("text");
  const links = all("text[data-link]");
  const edges = all("[data-to]");
  const names = labels.filter(el => el.hasAttribute("data-name"));
  const others = labels.filter(el => !el.hasAttribute("data-name"));
  const issues = [];
  const checks = {};
  const round = n => Number(n.toFixed(3));
  const key = el => el.id || el.dataset.to || el.textContent.trim().slice(0, 32) || el.tagName;

  function scale(el) {
    const m = el.getScreenCTM();
    if (!m || m.a <= 0 || m.d <= 0 || Math.abs(m.b) + Math.abs(m.c) + Math.abs(m.a - m.d) > 1e-6) {
      throw Error("unsupported transform");
    }
    return m.a;
  }

  // Count partial coverage separately. A missing measurement never contributes a zero.
  function measure(name, items, read, low, high = Infinity) {
    if (!items.length) {
      checks[name] = {unchecked: "no elements or pairs"};
      return;
    }
    const row = checks[name] = {total: items.length, measured: 0, failed: 0};
    let min = Infinity, max = -Infinity;
    for (const item of items) {
      const elements = Array.isArray(item) ? item : [item];
      try {
        const value = read(...elements);
        if (!Number.isFinite(value)) throw Error("unmeasurable");
        min = Math.min(min, value);
        max = Math.max(max, value);
        row.measured++;
        if (value < low || value > high) {
          row.failed++;
          if (row.failed <= 5) issues.push([name, elements.map(key), round(value)]);
        }
      } catch (error) {
        row.unchecked ??= {};
        const why = error.message;
        row.unchecked[why] = (row.unchecked[why] || 0) + 1;
        if (row.unchecked[why] === 1) issues.push([name, elements.map(key), why]);
      }
    }
    if (row.measured && high !== 0) {
      row.min = round(min);
      if (high !== Infinity) row.max = round(max);
    }
  }

  function stroke(el) {
    const style = getComputedStyle(el);
    if (style.stroke === "none") return 0;
    return parseFloat(style.strokeWidth) * (style.vectorEffect === "non-scaling-stroke" ? 1 : scale(el));
  }

  const boxes = new Map();
  function box(el) {
    if (boxes.has(el)) return boxes.get(el);
    scale(el);
    const style = getComputedStyle(el);
    // Measure continuous border and route envelopes even through intentional mask gaps.
    if (!el.checkVisibility({opacityProperty: true, visibilityProperty: true}) || style.filter !== "none" ||
        style.textShadow !== "none" || el.closest("[clip-path]")) throw Error("hidden or effects");
    if (el.hasAttribute("data-region") && el.localName !== "rect") throw Error("non-rectangular region");
    const r = el.getBoundingClientRect();
    let pad = stroke(el) / 2;
    if (el.localName === "g") {
      // Include the outside strokes of cards and labels in the complete group footprint.
      pad = 0;
      for (const part of el.querySelectorAll("rect, text, use, path, circle")) pad = Math.max(pad, stroke(part) / 2);
    }
    const result = {l: r.left - pad, r: r.right + pad, t: r.top - pad, b: r.bottom + pad};
    boxes.set(el, result);
    return result;
  }

  function inset(a, b) {
    return Math.min(a.l - b.l, b.r - a.r, a.t - b.t, b.b - a.b);
  }

  function gap(a, b) {
    return Math.hypot(Math.max(0, a.l - b.r, b.l - a.r), Math.max(0, a.t - b.b, b.t - a.b));
  }

  function pairs(elements) {
    return elements.flatMap((a, i) => elements.slice(i + 1).map(b => [a, b]));
  }

  const ids = new Map();
  for (const el of document.querySelectorAll("[id]")) ids.set(el.id, (ids.get(el.id) || 0) + 1);
  function target(id) {
    const el = document.getElementById(id);
    if (ids.get(id) !== 1 || !el || !svg.contains(el)) throw Error("missing or ambiguous target");
    return el;
  }

  const font = el => {
    box(el);
    if (el.querySelector("tspan, textPath")) throw Error("mixed text");
    return parseFloat(getComputedStyle(el).fontSize) * scale(el);
  };
  measure("names", names, font, 14);
  measure("labels", others, font, 12);
  measure("stroke", edges, el => { box(el); return stroke(el); }, illustrated ? 1.5 : 1.25, 1.5);
  for (const [name, items, min] of [["regionGap", regions, 64], ["nodeGap", nodes, 40]]) {
    const siblings = pairs(items).filter(([a, b]) => a.dataset.parent === b.dataset.parent);
    measure(name, siblings, (a, b) => gap(box(a), box(b)), min);
  }
  measure("inset", [...regions, ...nodes].filter(el => el.hasAttribute("data-parent")), el => {
    const parent = target(el.dataset.parent);
    if (!regions.includes(parent) || el === parent) throw Error("invalid parent");
    return inset(box(el), box(parent)) - stroke(parent);
  }, 32);

  const overlap = (a, b) => Number(gap(box(a), box(b)) === 0);
  measure("textOverlap", pairs(labels), overlap, 0, 0);
  measure("textNode", labels.flatMap(label => nodes.filter(n => !n.contains(label)).map(n => [label, n])),
    overlap, 0, 0);

  // Inside a region, measure to its inner stroke edge. Outside, measure to its outer edge.
  let intersections = 0;
  measure("linkBorder", links.flatMap(label => regions.map(region => [label, region])), (label, region) => {
    const a = box(label), b = box(region);
    const distance = Math.max(gap(a, b), inset(a, b) - stroke(region));
    if (distance === 0) intersections++;
    return distance;
  }, 8);
  if (checks.linkBorder.measured) checks.linkBorder.intersections = intersections;

  const directions = [];
  const ports = new Map();
  const terminals = edges.filter(el => el.dataset.to);
  measure("endpointError", terminals, el => {
    box(el);
    const dest = target(el.dataset.to);
    if (!["rect", "text"].includes(dest.localName)) throw Error("unsupported port");
    const r = box(dest);
    const length = el.getTotalLength();
    const m = el.getScreenCTM();
    const end = el.getPointAtLength(length).matrixTransform(m);
    const start = el.getPointAtLength(Math.max(0, length - 1 / scale(el))).matrixTransform(m);
    const dx = end.x - start.x, dy = end.y - start.y;
    directions.push([el.id || el.dataset.to, round(dx), round(dy)]);
    const horizontal = Math.abs(dx) > Math.abs(dy);
    if (!length || Math.min(Math.abs(dx), Math.abs(dy)) > 0.001) throw Error("non-orthogonal or empty end");
    const along = horizontal ? end.x : end.y;
    const cross = horizontal ? end.y : end.x;
    const sign = Math.sign(horizontal ? dx : dy);
    const near = horizontal ? r.l : r.t, far = horizontal ? r.r : r.b;
    const port = sign > 0 ? near : far;
    const offset = sign * (port - along);
    const corner = Math.min(cross - (horizontal ? r.t : r.l), (horizontal ? r.b : r.r) - cross);
    const radius = dest.localName === "rect" ? Math.max(dest.rx.baseVal.value, dest.ry.baseVal.value) * scale(dest) : 0;
    ports.set(el, corner - radius - stroke(dest) / 2);
    return Math.abs(offset - (regions.includes(dest) ? 7 : 0));
  }, 0, 1);
  measure("portClearance", terminals, el => ports.get(el), 0);

  const scroller = svg.parentElement;
  return {
    viewport: [innerWidth, innerHeight], scale: svg.getScreenCTM()?.a, illustrated,
    width: svg.getBoundingClientRect().width, pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    wrapperOverflow: scroller.scrollWidth - scroller.clientWidth, wrapperTabIndex: scroller.tabIndex,
    duplicateIds: [...ids].filter(([, count]) => count > 1).map(([id]) => id),
    elements: {nodes: nodes.length, regions: regions.length, text: labels.length, links: links.length, edges: edges.length},
    checks, directions, issueSamples: issues,
    unchecked: ["marker tips and orientation", "route overlap", "text vs own artwork, strokes and arrowheads", "title masks"]
  };
})
