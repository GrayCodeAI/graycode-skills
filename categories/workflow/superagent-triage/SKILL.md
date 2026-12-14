---
name: superagent-triage
description: Triage webhook triggers, superagent mandate tickets, Forge PR/MR checks, cross-session handoffs, and session outline/ZIP exports.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: workflow
tags: [superagent, forge, sessions, triage, workflow]
---

# Superagent trigger and PR/MR triage

Use this workflow when triaging automated triggers, multi-session queues, or pull/merge requests in Reflect.

## Steps

1. **Inspect active triggers and queue state.**
   - Review pending attention items via `/v1/superagent/attention` (or the `Superagent attention` section in `reflect web`) and identify active mandates/tickets.
   - Discover active sibling or prior runs with `SessionList` and pull concise summaries without bloating context (`@session:<id>` or `SessionControl`).

2. **Audit PR/MR status and CI checks.**
   - Use `Forge` (`view_current`, `view`, `list_open`, `create_draft`) to inspect branch mergeability, review decisions, and failing check runs across GitHub (`gh`) and GitLab (`glab`).
   - Never apply destructive repository mutations automatically; isolate risky experiments in `/children` worktrees first.

3. **Produce audit-ready handoffs.**
   - Summarize unresolved blockers cleanly, ask `/sidechat <question>` when quick clarification is needed without polluting main history, and export session artifacts via `/v1/sessions/{id}/outline` or `/v1/sessions/{id}/export` ZIP archives.
