---
name: security-review
description: Audit a change or a codebase for injection, authorization, secrets, unsafe deserialization and dependency risks, and report exploitable findings with evidence.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: security
tags: [security, audit, owasp]
---

# Security review

Review the code the user names, or the uncommitted change if they name nothing. Report only issues with a plausible path to exploitation; mark anything you cannot confirm as **unverified**.

## Map the attack surface

Identify where untrusted data enters: HTTP handlers, CLI arguments, environment variables, files, webhooks, message queues and responses from third-party services or language models. Follow each input to where it is used.

## Check

- **Injection:** input reaching a shell (`exec`, `system`, `sh -c`), SQL built with string concatenation, file paths (traversal with `..` or absolute paths), templates or HTML without escaping, regular expressions open to catastrophic backtracking.
- **Authentication and authorization:** every state-changing endpoint checks who the caller is and what they may touch. Object IDs from the request are scoped to the caller. Tokens are compared in constant time and expire.
- **Secrets:** no keys, tokens or passwords in source, tests, logs, error messages or URLs. Secrets come from the environment or a secret store.
- **Data handling:** no unsafe deserialization of untrusted data (pickle, YAML with arbitrary types, Java serialization). Uploads are size-limited and type-checked. Outbound requests to user-supplied URLs are restricted (SSRF).
- **Cryptography:** standard libraries only; no MD5 or SHA-1 for security; random values for tokens come from a cryptographic source.
- **Dependencies:** run the ecosystem's audit tool (`govulncheck`, `npm audit`, `pip-audit`, `cargo audit`) and report reachable advisories.

## Report

Most severe first. For each finding: severity (critical, high, medium, low), `path:line`, the attack (who sends what, and what they gain), and the fix. End with what you checked and found clean.
