# Security Policy — graycode-skills

## Reporting a vulnerability

**Do not open a public GitHub issue for security vulnerabilities.** Instead:

1. Open a private [GitHub Security Advisory](https://github.com/GrayCodeAI/graycode-skills/security/advisories/new), **or**
2. Email `security@graycodeai.com` with the details below.

Include in your report:

- A description of the issue (for example, prompt injection, malicious script
  payload, or registry publisher flaw) and the affected skill or tool file.
- Steps to reproduce.
- The git SHA or release asset timestamp you tested against.

**Response targets:**

- Initial acknowledgement: within **48 hours**.
- Triage and severity assessment: within **5 business days**.
- Fix and republish of `registry-latest`: within **30 days** for high/critical,
  **90 days** for medium/low.

## Security practices in this repo

- All skills are validated in CI by `tools/update_registry.py` before merge and
  before publishing `registry.json` to the `registry-latest` release.
- Skills that ship helper scripts are flagged with `"has_scripts": true` in
  `registry.json` so Reflect can surface them clearly.
- GitHub Actions are pinned to full commit SHAs and run with minimal token
  permissions (`contents: read` in CI, `contents: write` only in the publisher).
