# GrayCode skills

Skills for [Reflect](https://github.com/GrayCodeAI/reflect), the terminal coding agent. A skill is a `SKILL.md` file of instructions Reflect loads when a task calls for it.

## Use a skill

```bash
reflect skills search review                                    # search this index
reflect skills install GrayCodeAI/graycode-skills code-review   # install latest
reflect skills install code-review@1.0.0                        # install immutable version pin
reflect skills verify                                           # verify lockfile SHA-256 digests
```

## Skills

| Skill | Category | What it does |
| --- | --- | --- |
| `code-review` | engineering | Reviews a diff for bugs, risky changes and missing tests |
| `go-review` | engineering | Go-specific review: errors, concurrency, context, cleanup |
| `test-writer` | testing | Writes tests that fail without the change |
| `commit-message` | workflow | Writes a Conventional Commits message for staged changes |
| `spec-driven-build` | workflow | Iterative `/spec` workflow: interview, HTML mockups, slice-by-slice / Best-of-N build, repo-mapped child sessions, and clean restart |
| `goal-ralph-loop` | workflow | Bounded autonomous `/goal`, hierarchical `Timeline`, `Ralph` fresh-round convergence, and `Present` deliverables |
| `superagent-triage` | workflow | Superagent attention triage, `Forge` PR/MR check review, cross-session coordination, and ZIP/outline exports |
| `security-review` | security | Audits for injection, authorization, secrets and dependency risks |
| `docs-writer` | docs | Writes docs from the real code with verified examples |

## Add a skill

1. Create `categories/<category>/<name>/SKILL.md`. The directory name is the skill name, in lowercase kebab-case.
2. Start it with this frontmatter (one line per key; `tags` is an inline list):

   ```markdown
   ---
   name: my-skill
   description: One line, at most 280 characters, saying what the skill does and when to use it.
   version: 1.0.0
   author: Your Name
   license: MIT
   category: engineering
   tags: [one, two]
   ---
   ```

3. Add a declarative benchmark suite at `benchmarks/<name>/cases.json` aligned with your skill's `version`.
4. Validate skills, benchmarks, and deterministic bundles before opening a pull request:

   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools -p 'test_*.py' -v
   python3 tools/update_registry.py --check
   python3 tools/verify_benchmarks.py --check --report
   python3 tools/bundle_skills.py --out-dir dist/bundles --verify
   ```

Every push to `main` builds deterministic `.tar.gz` bundles, signs them and `registry.json` with keyless Sigstore Cosign, publishes immutable per-version releases (`skill/<name>/v<version>`), and updates the [`registry-latest`](https://github.com/GrayCodeAI/graycode-skills/releases/tag/registry-latest) release that Reflect reads.

## Update a published skill

Choose a new version whenever a file in the skill changes, including the
executable bit of a bundled script. Update the benchmark's `skill_version` too.
To check a change against a downloaded copy of the last published registry,
run these commands from the repo root.

```bash
python3 tools/bundle_skills.py --out-dir dist/bundles --verify
python3 tools/update_registry.py --check --bundle-manifest dist/bundles/bundle-manifest.json --previous-registry prev-registry.json
```

The publisher checks the previous registry when release tags exist. It stops
if history is missing or damaged, a published pin would disappear, or a
rebuilt archive differs from its release. Restore the previous registry or
publish the edited skill under a new version before retrying.

## License

MIT
