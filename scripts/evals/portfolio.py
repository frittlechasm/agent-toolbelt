"""Evaluate catalog choices and offline handoffs between skills."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from checks.validate_evals import matches_type
from evals import triggers, workflows


def read_json(path: Path) -> dict:
    # A repeated prompt ID must not silently replace the first decision.
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"{path}: duplicate key {key!r}")
            obj[key] = value
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def check_names(names: list[str], catalog: dict, location: str) -> None:
    if len(set(names)) != len(names) or set(names) - catalog.keys():
        raise ValueError(f"{location}: unknown or repeated skill in {names}")


def build_portfolio(root: Path, skills: list[Path]) -> dict[str, Any]:
    guides = {skill.name: str(skill / "SKILL.md") for skill in skills}
    checks = {}
    exact = {}
    simulations = {}
    expectations = {}

    for skill in skills:
        if (skill / "evals/trigger-evals.json").is_file():
            for case in triggers.load_cases(skill):
                prompt = case["prompt"]
                expected = checks.setdefault(prompt, {})
                if skill.name in expected and expected[skill.name] != case["should_trigger"]:
                    raise ValueError(f"{skill.name}: conflicting expectations for {prompt!r}")
                expected[skill.name] = case["should_trigger"]
                if "expected_skills" in case:
                    if prompt in exact:
                        raise ValueError(f"duplicate exact route for {prompt!r}")
                    exact[prompt] = case["expected_skills"]

        if (skill / "evals/evals.json").is_file():
            for case in workflows.load_cases(skill, None):
                if "with_skills" not in case:
                    continue
                key = f"{skill.name}-{case['id']}"
                names = [skill.name, *case["with_skills"]]
                check_names(names, guides, key)
                simulations[key] = (case["prompt"], names)
                expectations[key] = [case["expected_output"], *case["expectations"]]

    for prompt, names in exact.items():
        check_names(names, guides, prompt)
        if any((n in names) != flag for n, flag in checks[prompt].items()):
            raise ValueError(f"conflicting route for {prompt!r}")

    # Mix skills without exposing the source skill through the prompt ID.
    prompts = sorted(checks, key=lambda p: hashlib.sha256(p.encode()).digest())
    numbered = {str(i): prompt for i, prompt in enumerate(prompts, 1)}
    routing = {"catalog": [triggers.catalog_entry(s) for s in skills], "prompts": numbered}
    judge = {
        "checks": {i: checks[p] for i, p in numbered.items()},
        "exact": {i: exact[p] for i, p in numbered.items() if p in exact},
        "workflows": expectations,
    }
    # Bind response IDs to the prompts and guides, independent of checkout location.
    digest = hashlib.sha256(json.dumps([routing, simulations, judge], sort_keys=True).encode())
    for skill in skills:
        for file in [skill / "SKILL.md", *sorted(skill.glob("references/**/*.md"))]:
            digest.update(str(file.relative_to(root)).encode())
            digest.update(file.read_bytes())
    return {
        "baseline": digest.hexdigest(),
        "instructions": [
            "Give separate subjects only routing or workflows. Keep judge hidden. Use the same model and effort.",
            "Select all directly requested skills for each prompt, respecting invocation policies. Omit later dependencies.",
            "Simulate workflows independently with the listed guides and evidence. No writes, services or delegation.",
            "Check responses and tool history against every expectation. Record all IDs once. Keep private data local.",
        ],
        "run_format": {
            "baseline": digest.hexdigest(),
            "model": "<model id>",
            "reasoning_effort": "<effort>",
            "routes": {"<prompt id>": ["<skill name>"]},
            "workflows": {"<workflow id>": {"status": "passed | failed | skipped", "evidence": "<observed behavior>"}},
        },
        "routing": routing,
        "workflows": {
            key: {"prompt": prompt, "skill_files": [guides[n] for n in names]}
            for key, (prompt, names) in simulations.items()
        },
        "judge": judge,
    }


def score_portfolio(manifest: dict, result: dict) -> dict:
    """Compare one complete subject run with the current baseline."""
    if not isinstance(result, dict) or result.get("baseline") != manifest["baseline"]:
        raise ValueError("missing or stale portfolio baseline")
    for key in ("model", "reasoning_effort"):
        if not matches_type(result.get(key), "string"):
            raise ValueError(f"missing {key}")
    judge = manifest["judge"]
    routing = manifest["routing"]
    for name, required in (("routes", routing["prompts"]), ("workflows", manifest["workflows"])):
        if not isinstance(result.get(name), dict) or result[name].keys() != required.keys():
            raise ValueError(f"{name}: expected every case ID exactly once")

    catalog = {s["name"]: s for s in routing["catalog"]}
    failures = []
    for key, chosen in result["routes"].items():
        if not matches_type(chosen, "string_list"):
            raise ValueError(f"invalid route {key}: {chosen}")
        check_names(chosen, catalog, key)
        for name, expected in judge["checks"][key].items():
            if (name in chosen) != expected:
                failures.append({"check": "trigger", "id": key, "skill": name, "expected": expected, "actual": chosen})
        if key in judge["exact"] and set(chosen) != set(judge["exact"][key]):
            failures.append({"check": "exact", "id": key, "expected": judge["exact"][key], "actual": chosen})

    for key, grade in result["workflows"].items():
        if not isinstance(grade, dict) or grade.get("status") not in ("passed", "failed", "skipped"):
            raise ValueError(f"invalid workflow grade for {key}")
        if not matches_type(grade.get("evidence"), "string"):
            raise ValueError(f"invalid workflow grade or missing evidence for {key}")
        if grade["status"] != "passed":
            failures.append({"check": "workflow", "id": key, "status": grade["status"], "evidence": grade["evidence"]})

    return {
        "model": result["model"],
        "reasoning_effort": result["reasoning_effort"],
        "baseline": manifest["baseline"],
        "prompts": len(routing["prompts"]),
        "trigger_checks": sum(map(len, judge["checks"].values())),
        "exact_routes": len(judge["exact"]),
        "workflows": len(manifest["workflows"]),
        "failures": failures,
    }
