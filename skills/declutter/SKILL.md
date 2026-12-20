---
name: declutter
description: Simplify code, skills or agent instructions, assess tests or improve runtime performance. Skip refactors solely to lower a complexity score.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

# Declutter

Preserve behavior and essential guidance. State implicit scope first. Skip requests solely to lower a complexity score.

Edit only on request. For read-only reviews, inspect without writing files or running mutating commands, even on scratch copies.
Report anything you couldn't verify within those limits.

- Trace callers, data flow, indirect consumers and tests before deleting code.
  Before rewriting a safeguard, check whether it's still needed. Propose removing obsolete checks and their call sites. Explain any protection lost.
- Look for dead code, duplication, wrappers, standard replacements, weak tests and repeated work. Fix useful tests and remove low-value ones.
  Share UI only for matching design and behavior. Avoid caching by default.
- Support bottlenecks with profiles, benchmarks or scaling analysis. Benchmark targets end to end against equivalent work before and after.
  Repeat runs and report variation, errors and skips. If stalled, try another design or explain the constraint. Remeasure the smallest useful rewrite.
- Check what agents load. Delete generic advice outright. Don't turn it into new requirements.
  Remove duplicate, obsolete and script-handled steps. Reference other skills as needed.
  Keep decision-changing details. Compare scope, conditions, exceptions, quantities, obligations, permissions, output and failure checks.
  Evaluate identical prompts at equal model and effort, including a nearby non-trigger.
- Report actionable findings with locations, benefits and risks, or say none.
  Before deletion, ask only about unclear uses of public APIs, schemas or stored formats. Verify changes, measure gains and flag open issues.
