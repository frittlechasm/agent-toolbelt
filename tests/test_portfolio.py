from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evals.portfolio import build_portfolio, read_json, score_portfolio  # noqa: E402
from evals.workflows import build_workflow_manifest  # noqa: E402


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.skills = [self.root / "one", self.root / "two"]
        for skill in self.skills:
            (skill / "evals").mkdir(parents=True)
            (skill / "SKILL.md").write_text(f"---\nname: {skill.name}\ndescription: Select {skill.name}.\n---\n")
        self.write("one", "trigger-evals.json", [
            {"id": 1, "prompt": "shared", "should_trigger": True},
            {"id": 2, "prompt": "neither", "should_trigger": False, "expected_skills": []},
            {"id": 3, "prompt": "both", "should_trigger": True, "expected_skills": ["one", "two"]},
        ])
        self.write("two", "trigger-evals.json", [{"id": 1, "prompt": "shared", "should_trigger": False}])
        self.write("one", "evals.json", [{
            "id": 4, "prompt": "combine", "with_skills": ["two"], "expected_output": "hidden",
            "files": [], "expectations": ["both steps"],
        }])
        self.manifest = build_portfolio(self.root, self.skills)
        self.ids = {p: k for k, p in self.manifest["routing"]["prompts"].items()}
        self.result = {
            "baseline": self.manifest["baseline"],
            "model": "subject",
            "reasoning_effort": "high",
            "routes": {self.ids["shared"]: ["one"], self.ids["neither"]: [], self.ids["both"]: ["two", "one"]},
            "workflows": {"one-4": {"status": "passed", "evidence": "both steps completed"}},
        }

    def write(self, name, filename, cases):
        path = self.root / name / "evals" / filename
        path.write_text(json.dumps({"skill_name": name, "evals": cases}))

    def test_shared_prompt_and_blind_workflow(self):
        judge = self.manifest["judge"]
        self.assertEqual(judge["checks"][self.ids["shared"]], {"one": True, "two": False})
        self.assertEqual(judge["workflows"]["one-4"], ["hidden", "both steps"])
        self.assertNotIn("hidden", json.dumps(self.manifest["workflows"]))
        self.assertEqual(score_portfolio(self.manifest, self.result)["failures"], [])

    def test_single_skill_run_loads_the_same_guides(self):
        case = build_workflow_manifest(self.skills[:1], [4], catalog=self.skills)["cases"][0]
        self.addCleanup(shutil.rmtree, case["workspace"])
        subject = case["subject"]
        self.assertEqual([subject["skill_file"], *subject["additional_skill_files"]],
                         self.manifest["workflows"]["one-4"]["skill_files"])

    def test_extra_missing_and_skipped(self):
        self.result["routes"] = {self.ids["shared"]: ["two"], self.ids["neither"]: ["two"], self.ids["both"]: ["one"]}
        self.result["workflows"]["one-4"]["status"] = "skipped"
        failures = score_portfolio(self.manifest, self.result)["failures"]
        self.assertCountEqual([f["check"] for f in failures], ["trigger", "trigger", "exact", "exact", "workflow"])

    def test_unspecified_skill_is_ungraded(self):
        (self.skills[1] / "evals/trigger-evals.json").unlink()
        manifest = build_portfolio(self.root, self.skills)
        self.result["baseline"] = manifest["baseline"]
        self.result["routes"][self.ids["shared"]].append("two")
        self.assertEqual(score_portfolio(manifest, self.result)["failures"], [])

    def test_reject_invalid_answers(self):
        for answer in (["one", "one"], ["unknown"], "one"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                self.result["routes"][self.ids["shared"]] = answer
                score_portfolio(self.manifest, self.result)
        self.result["routes"] = {}
        with self.assertRaisesRegex(ValueError, "every case"):
            score_portfolio(self.manifest, self.result)

    def test_reject_stale_results_after_guide_change(self):
        guide = self.skills[0] / "SKILL.md"
        guide.write_text(guide.read_text() + "New rule")
        with self.assertRaisesRegex(ValueError, "baseline"):
            score_portfolio(build_portfolio(self.root, self.skills), self.result)

    def test_repeated_prompt_id_cannot_hide_a_failure(self):
        run = self.root / "run.json"
        run.write_text('{"routes":{"1":["two"],"1":["one"]}}')
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            read_json(run)

    def test_reject_invalid_exact_routes(self):
        for names in (["two"], ["unknown"], ["one", "one"]):
            self.write("two", "trigger-evals.json", [
                {"id": 1, "prompt": "shared", "should_trigger": False, "expected_skills": names},
            ])
            with self.subTest(names=names), self.assertRaises(ValueError):
                build_portfolio(self.root, self.skills)

    def test_missing_partner_is_not_silently_ignored(self):
        self.write("one", "trigger-evals.json", [{"id": 1, "prompt": "shared", "should_trigger": True}])
        with self.assertRaisesRegex(ValueError, "two"):
            build_portfolio(self.root, self.skills[:1])
