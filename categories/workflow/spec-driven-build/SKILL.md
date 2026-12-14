---
name: spec-driven-build
description: Build complex projects iteratively with /spec: interview the user with CAPA memory, prototype & self-check HTML mockups, execute fresh-context slices (--parallel / --best-of), manage sandboxed repo-mapped child worktrees, and restart safely.
version: 1.2.0
author: GrayCodeAI
license: MIT
category: workflow
tags: [spec, workflow, mockups, child-sessions, sandbox]
---

# Spec-driven iterative build

Build complex projects piece by piece instead of one-shotting from a prompt or rough spec. Keep high-judgment design, interviewing, and task decomposition in the main thread; only fan out to independent child sessions after the interfaces and slices are clear.

## Steps

1. **Interview before designing or coding.**
   Start `/spec <what to build>` (or interview directly in Plan mode). Whenever requirements, UX flows, or architectural tradeoffs are ambiguous:
   - Call `AskUserQuestion` with concrete choices and tradeoffs instead of guessing silently.
   - Settled answers persist in CAPA clarification memory (`internal/features/taste`) so recurring preferences are reused instead of re-asked.
   - Record locked-in answers durably with `SpecInterview` (`action='record'`) so decisions persist in `.reflect/specs/<slug>/interview.md`.

2. **Establish why, constraints, and what/how.**
   - Write `proposal.md` via `Proposal` and initialize non-negotiable rules via `Constitution` (`action='init'`).
   - Draft `spec.md` (`Specify`) and `design.md` (`Design`) with clear scope boundaries and interfaces.

3. **Prototype & visually verify interactive HTML mockups for core flows.**
   For UI- or interaction-heavy projects, do not rely on prose alone:
   - Write clickable HTML+CSS+JS prototypes using `SpecMockup` (`action='write'`), which serves `.reflect/specs/<slug>/mockups/` on an isolated loopback server with live reload.
   - Run `SpecMockup` (`action='verify'`) or `/spec mockup verify [file]` to catch JS console errors, uncaught exceptions, blank renders, or horizontal overflow and capture `.verify-*.png` before presenting to the user.
   - Launch preview (`action='preview'` or `/spec mockup open`), iterate with the user until the flows feel right, and record sign-off with `SpecMockup` (`action='approve'`, `notes='...'`).

4. **Break down in the main thread — never delegate coupled planning.**
   - Do **not** spawn sub-agents or swarms to decompose a single coupled problem; keep the main thread holding the full spec, interview notes, and mockups.
   - Call `Plan` and `Tasks` to break work into numbered, verifiable slices (`## 1. Phase ...` with `- [ ]` checkboxes).
   - Call `ApproveImplementation` before making workspace edits.

5. **Build piece by piece (fresh-context slices or sandboxed child sessions).**
   - **Fresh-context Ralph loop:** Run `/spec run [--verify "<cmd>"] [--max N] [--parallel] [--best-of N] [--sandbox auto|os]` or `reflect spec run` to implement each unchecked `tasks.md` slice in its own clean `Session` context window with hard verification backpressure before checking `- [x]` (and with `--parallel`, fan out independent DAG tasks across isolated git worktrees before merging verified branches sequentially, or use `--best-of N` to compete N candidates and merge the smallest verified patch).
   - **Manual sequential stepping:** Implement one phase at a time, run targeted tests, check off tasks in `tasks.md`, and call `SpecAdvancePhase` (or `/spec next`). Inspect progress anytime with `/spec phases`.
   - **Cleanly separable parallel slices:** Once shared contracts are locked down, spin off independent implementation slices using `Agent` or `MultiAgent` (`subagent_type='general-purpose'`, `isolation='worktree'`, `sandbox='auto'` for OS-level `bwrap`/`seatbelt` containment when available, descriptive `branch`, optional `context_files`). Child sessions automatically receive a token-budgeted `<repo-map>` symbol overview alongside pinned context files. Manage child branches with `/children`, `/children compare`, `/children diff <id>`, `/children merge <id> [merge|squash|ff]`, `/children drop <id>`, or resume via `/resume <child-id>`.

6. **Throw out and restart safely when an attempt diverges.**
   If assumptions break down or edits become tangled across files, do not keep patching a drifted pass:
   - Run `/spec restart --stash [reason]` (or `SpecRestart`) to snapshot uncommitted workspace changes onto the git stash stack, archive the previous spec attempt to `.reflect/specs/.archive/`, distill failures and constraints into `learnings.md`, optionally preserve approved `mockups/`, and restart cleanly from `Proposal`.
