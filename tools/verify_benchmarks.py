#!/usr/bin/env python3
"""Validate declarative skill benchmark suites under benchmarks/<skill>/cases.json.

Usage:
    python3 tools/verify_benchmarks.py --check
    python3 tools/verify_benchmarks.py --report

Pure Python stdlib so CI remains dependency-free. Checks that every skill in
categories/ has a valid benchmark suite, version alignment with SKILL.md,
non-empty test cases with required and forbidden behavior assertions, and
deterministic SHA-256 suite digests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def canonical_suite_sha256(data: dict) -> str:
    """Compute a stable SHA-256 digest over the benchmark definition (excluding evaluation runtime metadata)."""
    normalized = {
        "skill": data.get("skill"),
        "skill_version": data.get("skill_version"),
        "min_pass_rate": data.get("min_pass_rate"),
        "cases": data.get("cases"),
    }
    payload = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_benchmark(skill_name: str, skill_version: str, skill_body: str, root: Path = ROOT) -> tuple[dict | None, list[str]]:
    """Load and validate benchmarks/<skill_name>/cases.json against the skill's SKILL.md."""
    suite_path = root / "benchmarks" / skill_name / "cases.json"
    rel = f"benchmarks/{skill_name}/cases.json"
    if not suite_path.is_file():
        return None, [f"{rel}: missing benchmark suite for skill {skill_name!r}"]

    try:
        raw = json.loads(suite_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        return None, [f"{rel}: invalid JSON: {err}"]

    if not isinstance(raw, dict):
        return None, [f"{rel}: benchmark document must be a JSON object"]

    errors: list[str] = []
    if raw.get("skill") != skill_name:
        errors.append(f"{rel}: skill {raw.get('skill')!r} does not match {skill_name!r}")
    if raw.get("skill_version") != skill_version:
        errors.append(
            f"{rel}: skill_version {raw.get('skill_version')!r} does not match SKILL.md version {skill_version!r}"
        )

    min_pass_rate = raw.get("min_pass_rate")
    if not isinstance(min_pass_rate, (int, float)) or not (0.0 < float(min_pass_rate) <= 1.0):
        errors.append(f"{rel}: min_pass_rate must be a number in (0, 1.0]")

    cases = raw.get("cases")
    if not isinstance(cases, list) or len(cases) < 2:
        errors.append(f"{rel}: cases must contain at least 2 benchmark cases")
        cases = []

    seen_ids: set[str] = set()
    lower_body = skill_body.lower()
    for idx, case in enumerate(cases):
        prefix = f"{rel}: cases[{idx}]"
        if not isinstance(case, dict):
            errors.append(f"{prefix}: case must be an object")
            continue
        cid = case.get("id")
        if not isinstance(cid, str) or not CASE_ID.match(cid):
            errors.append(f"{prefix}: id {cid!r} must be lowercase kebab-case")
        elif cid in seen_ids:
            errors.append(f"{prefix}: duplicate case id {cid!r}")
        else:
            seen_ids.add(cid)

        prompt = case.get("prompt")
        if not isinstance(prompt, str) or len(prompt.strip()) < 15:
            errors.append(f"{prefix}: prompt must be at least 15 characters")

        req_behaviors = case.get("required_behaviors")
        if not isinstance(req_behaviors, list) or not req_behaviors or not all(isinstance(x, str) and x.strip() for x in req_behaviors):
            errors.append(f"{prefix}: required_behaviors must be a non-empty list of strings")

        forb_behaviors = case.get("forbidden_behaviors")
        if not isinstance(forb_behaviors, list) or not forb_behaviors or not all(isinstance(x, str) and x.strip() for x in forb_behaviors):
            errors.append(f"{prefix}: forbidden_behaviors must be a non-empty list of strings")

        # Optional deterministic skill-instruction contract tokens checked directly against SKILL.md.
        contract_terms = case.get("skill_must_cover", [])
        if contract_terms:
            if not isinstance(contract_terms, list) or not all(isinstance(x, str) and x.strip() for x in contract_terms):
                errors.append(f"{prefix}: skill_must_cover must be a list of non-empty strings")
            else:
                for term in contract_terms:
                    if term.lower() not in lower_body:
                        errors.append(f"{prefix}: SKILL.md does not cover required benchmark term {term!r}")

    suite_sha = canonical_suite_sha256(raw)

    verified = False
    pass_rate = 0.0
    evaluated_version = ""
    evaluated_at = ""
    evaluation = raw.get("evaluation")
    if evaluation is not None:
        if not isinstance(evaluation, dict):
            errors.append(f"{rel}: evaluation must be an object")
        else:
            passed = evaluation.get("passed")
            total = evaluation.get("total")
            eval_ver = evaluation.get("evaluated_version", "")
            eval_at = evaluation.get("evaluated_at", "")
            # bool is a subclass of int; reject True/False as counts.
            if (
                isinstance(passed, bool)
                or isinstance(total, bool)
                or not isinstance(passed, int)
                or not isinstance(total, int)
                or total <= 0
                or passed < 0
                or passed > total
            ):
                errors.append(f"{rel}: evaluation requires valid integer 0 <= passed <= total (total > 0)")
            elif total < len(cases):
                errors.append(f"{rel}: evaluation total ({total}) is less than suite case count ({len(cases)})")
            else:
                pass_rate = round(passed / total, 4)
                evaluated_version = str(eval_ver)
                evaluated_at = str(eval_at)
                if (
                    isinstance(min_pass_rate, (int, float))
                    and evaluated_version == skill_version
                    and pass_rate >= float(min_pass_rate)
                ):
                    verified = True

    if errors:
        return None, errors

    return {
        "suite_path": rel,
        "suite_sha256": suite_sha,
        "case_count": len(cases),
        "min_pass_rate": float(min_pass_rate),
        "verified": verified,
        "pass_rate": pass_rate,
        "evaluated_version": evaluated_version,
        "evaluated_at": evaluated_at,
    }, []


def verify_all_benchmarks(root: Path = ROOT) -> tuple[dict[str, dict], list[str]]:
    """Validate benchmarks for every SKILL.md in the repository."""
    import update_registry as reg

    paths = sorted(root.glob("categories/*/*/SKILL.md"))
    if not paths:
        return {}, ["no skills found under categories/"]
    results: dict[str, dict] = {}
    errors: list[str] = []
    for path in paths:
        try:
            fields, body = reg.parse_skill(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            errors.append(f"{path.relative_to(root)}: {err}")
            continue
        name = fields.get("name", path.parent.name)
        version = fields.get("version", "")
        summary, errs = load_benchmark(name, version, body, root=root)
        errors.extend(errs)
        if summary is not None:
            results[name] = summary
    return results, errors


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate declarative skill benchmark suites.")
    parser.add_argument("--check", action="store_true", help="Fail if any skill benchmark is missing or invalid.")
    parser.add_argument("--report", action="store_true", help="Print a summary table of benchmark verification status.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    args = parse_args(argv)
    results, errors = verify_all_benchmarks(root=root)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    if args.report:
        for name, info in sorted(results.items()):
            status = "VERIFIED" if info["verified"] else "UNVERIFIED"
            print(
                f"{name:22s} v={info['evaluated_version'] or '-':8s} "
                f"cases={info['case_count']:2d} pass={info['pass_rate']*100:5.1f}% [{status}]"
            )
    else:
        verified_count = sum(1 for info in results.values() if info["verified"])
        print(f"{len(results)} skill benchmarks valid ({verified_count} verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
