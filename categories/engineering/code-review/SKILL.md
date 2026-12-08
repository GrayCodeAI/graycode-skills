---
name: code-review
description: Review a diff for correctness bugs, risky changes and missing tests, and report findings ranked by severity with file and line references.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: engineering
tags: [review, quality, diff]
---

# Code review

Review the change the user points at (a diff, a branch, a pull request or a set of files). If they name nothing, review the uncommitted changes (`git diff HEAD`).

## Process

1. Read the whole diff first, then open the surrounding code for every hunk you comment on. Never judge a hunk from the diff alone.
2. Work out what the change is meant to do from the commit message, the PR description or the code itself.
3. Check each changed behaviour against that intent:
   - **Correctness:** off-by-one errors, wrong conditions, nil or empty inputs, error paths that are swallowed or return the wrong value, races on shared state, resource leaks.
   - **Contracts:** changed function signatures, response shapes, file formats or config keys that existing callers rely on. Search for callers before claiming something is safe.
   - **Security:** untrusted input reaching a shell, SQL, a file path or HTML; secrets in code or logs; authorization checks that were removed or bypassed.
   - **Tests:** new behaviour without a test, tests that would still pass if the change were reverted, deleted assertions.
4. Run the project's tests or linters for the touched packages when you can, and use their output as evidence.

## Report

List findings most severe first. For each one give:

- `path:line` and a one-line statement of the defect;
- a concrete failure: the input or state that produces the wrong result;
- the smallest fix you would make.

Mark each finding **bug**, **risk** or **nit**. Leave out style preferences the project's formatter or linter already enforces. If you find nothing worth reporting, say so plainly and name what you checked.
