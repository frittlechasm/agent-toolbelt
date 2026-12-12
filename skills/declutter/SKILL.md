---
name: declutter
description: Simplify code or skills, find weak or flaky tests, review performance, or optimize toward a measurable target.
metadata:
    scope: global
    agents: claude, codex, antigravity
    machines: all
---

# Declutter

Preserve intended behavior and essential guidance. If scope is implicit, state what you will review before starting.

## Code review

- Trace callers, data producers and consumers, and related helpers and tests before removing code.
    - Check indirect uses through framework wiring, reflection, config, scheduled jobs, and external consumers.
    - For legacy checks, explain what protection would be lost after accounting for other safeguards.
    - Passing tests alone cannot establish that a deletion is safe.
- Start with unused or duplicate code, needless wrappers, and custom code that the standard library, platform, or a current dependency can replace.
- Look for duplicate or unreliable tests, weak checks, tests that copy the code's logic, and mocks that skip the behavior being tested.
- Remove tests that add little confidence. Fix useful tests.
- Share a UI component only when its uses need the same behavior and design.
- Check for repeated work, inefficient queries, unnecessary I/O, and needless rendering. Avoid caching by default.

## Performance

- Support bottleneck claims with a profile, benchmark, or analysis of how work scales with input size.
- For a target, benchmark the exact scenario first. Iterate against that baseline. A faster substep alone cannot establish an end-to-end gain.
- Compare equivalent work under the same conditions. Count errors and skipped work. Repeat runs that guide decisions and report variation.
- If progress stalls short of the target, try a different design within scope or explain which constraint blocks further gains.
- For experimental rewrites, isolate the smallest maintainable change that keeps most of the gain. Measure it against the original baseline.

## Skills, comments, and documentation

- Delete advice the model can infer, steps scripts already handle, and obsolete or duplicate instructions.
- Keep constraints, rationale, examples, and setup details only when they change a decision or prevent a mistake.
- Reference other skills when needed without repeating their instructions.

## Findings and changes

- Report only findings worth acting on. Include file references, expected benefit, and risks to current behavior. Say when no change is needed.
- Edit only when the user asks. Within scope, remove unused code without asking about each deletion.
  Ask first only when use is unclear and the code is a public API, schema, or stored data format.
- Verify changed behavior. Report gains only with before-and-after measurements. Flag worthwhile findings left open.
