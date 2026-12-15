---
name: goal-ralph-loop
description: Drive multi-step objectives to verified completion using /goal auto-rounds, hierarchical Timeline trees, bounded Ralph convergence handoffs, and Present deliverables.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: workflow
tags: [goal, ralph, timeline, deliverables, workflow]
---

# Goal and bounded Ralph convergence loop

Use this workflow when a multi-step engineering objective needs structured decomposition, weighted progress tracking, and verified deliverables without unbounded looping.

## Workflow

1. **Anchor the objective cleanly.**
   - Arm a durable session goal with `/goal <objective>` (or pause/resume with `/goal pause` and `/goal resume`).
   - Decompose outcomes into a weighted hierarchy with `Timeline` (`ops`, statuses `pending` / `in_progress` / `done` / `blocked`) rather than keeping ad-hoc mental checklists.

2. **Converge in bounded fresh rounds (`Ralph`).**
   - When an iterative build/test/fix cycle needs fresh context, run `Ralph` with an explicit convergence budget (`max_rounds`), passing strict handoff summaries (`completed`, `remaining`, `blockers`, `next_action`) between rounds.
   - Respect user interjections immediately: pause autonomous continuation whenever the user redirects scope.

3. **Verify before reporting deliverables.**
   - Use `StrReplaceEditor` or workspace edit tools only after reading/observing target files (`FSObservationTracker`).
   - Run targeted tests and build checks, inspect per-turn `workspace-changes` snapshots, and call `Present` on final user-facing files/reports before concluding.
