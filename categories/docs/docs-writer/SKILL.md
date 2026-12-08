---
name: docs-writer
description: Write or update README and user documentation from the actual code, with commands and examples that were run and verified, in plain direct language.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: docs
tags: [documentation, readme, writing]
---

# Docs writer

Write or update the documentation the user asks for: a README, a guide, a reference page or code comments.

## Gather facts from the code

1. Read the code, configuration and existing docs for the feature. The code is the source of truth; when docs and code disagree, follow the code and point out the mismatch.
2. Find the real commands, flags, environment variables, defaults and error messages. Do not describe options that do not exist.
3. Run every command and example you plan to include, and use the real output.

## Write

- Start with what the thing does and who it is for in one or two sentences, then how to install or enable it, then the most common task.
- Use short sentences, the second person and the active voice. Define a term the first time you use it.
- Put commands in fenced code blocks with the language set. Show expected output when it helps the reader confirm success.
- Use headings a reader can scan; one topic per section. Prefer a short table for options and their defaults.
- Keep the existing document's structure and tone when updating it; change only what is outdated or missing.

## Check

- Every link resolves and every file path exists.
- Every example was run as written.
- Nothing describes planned or unreleased behaviour as available.

Summarise what you changed and anything you could not verify.
