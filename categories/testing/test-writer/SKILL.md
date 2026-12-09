---
name: test-writer
description: Write focused tests for new or changed behaviour that fail without the change, using the project's existing test framework, helpers and conventions.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: testing
tags: [testing, tdd, coverage]
---

# Test writer

Write tests for the behaviour the user names, or for the uncommitted change if they name nothing.

## Before writing

1. Find the existing tests for the code under test and copy their style: framework, file naming, helpers, fixtures and assertion library. Do not add a new test dependency.
2. List the behaviours to cover: the main success path, each documented error, boundaries (empty, one, many, maximum), and any bug the change fixes.

## Writing

- One behaviour per test, named after the behaviour (`rejects an expired token`, `TestParse_EmptyInput`).
- Arrange, act, assert. Assert on outputs and observable effects, not on private implementation details.
- Use real objects where they are cheap; fake only slow or external boundaries (network, clock, filesystem outside a temp dir).
- Keep tests deterministic: fixed seeds, injected clocks, temp directories, no dependence on test order or the developer's machine.
- For a bug fix, write the test first and confirm it fails for the right reason before the fix is applied.

## Verify

1. Run the new tests and the rest of the package; all must pass.
2. Prove each test is meaningful: temporarily break the code it covers (or revert the change) and confirm the test fails. Restore the code afterwards.
3. Report which behaviours are covered, the command you ran, and anything you chose not to test and why.
