from __future__ import annotations

import json
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_CREATOR = ROOT / "domains" / "frontend" / "skills" / "skill-creator" / "scripts"
SDD = ROOT / "domains" / "frontend" / "skills" / "subagent-driven-development" / "scripts"


def run(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if result.returncode:
        raise AssertionError(f"{args[0]} exited {result.returncode}:\n{result.stderr}")
    return result


class VSCodeConversionTests(unittest.TestCase):
    def test_catalog_validator(self) -> None:
        result = run(sys.executable, "scripts/validate.py", "--plugin", "frontend")
        self.assertIn("frontend: validation passed", result.stdout)

    def test_skill_creator_validates_local_frontmatter_and_packages_from_another_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            working = Path(temp)
            skill = working / "技能" / "example-skill"
            skill.mkdir(parents=True)
            content = (
                "---\nname: example-skill\ndescription: 檢查繁體中文技能。\n"
                "argument-hint: '[files]'\nuser-invocable: false\n"
                "disable-model-invocation: true\ncontext: fork\n---\n\nCheck the supplied files.\n"
            )
            (skill / "SKILL.md").write_text(content, encoding="utf-8")
            result = run(sys.executable, str(SKILL_CREATOR / "quick_validate.py"), str(skill), cwd=working)
            self.assertIn("Skill is valid!", result.stdout)
            output = working / "packages"
            run(sys.executable, str(SKILL_CREATOR / "package_skill.py"), str(skill), str(output), cwd=working)
            with zipfile.ZipFile(output / "example-skill.skill") as archive:
                self.assertEqual((skill / "SKILL.md").read_bytes(), archive.read("example-skill/SKILL.md"))

    def test_skill_creator_rejects_invalid_local_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / "example-skill"
            skill.mkdir()
            for fields in (
                'user-invocable: "false"',
                'disable-model-invocation: "true"',
                "argument-hint: [files]",
                "context: inline",
                "model: invented-model",
            ):
                with self.subTest(fields=fields):
                    (skill / "SKILL.md").write_text(
                        f"---\nname: example-skill\ndescription: Check files.\n{fields}\n---\nCheck files.\n",
                        encoding="utf-8",
                    )
                    result = subprocess.run(
                        [sys.executable, str(SKILL_CREATOR / "quick_validate.py"), str(skill)],
                        text=True, encoding="utf-8", capture_output=True,
                    )
                    self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_plugin_build_follows_agent_plugins_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "plugin"
            sys.path.insert(0, str(ROOT / "tools"))
            from skillkit import cli
            cli.build_plugin("frontend", out)
            manifest = json.loads((out / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual("frontend-skill", manifest["name"])
            self.assertEqual("https://agent-plugins.org/schemas/1.0.0/plugin.schema.json", manifest["$schema"])
            self.assertNotIn("type", manifest)
            skills = sorted(path.name for path in (out / "skills").iterdir())
            self.assertEqual(49, len(skills))
            self.assertTrue(all((out / "skills" / name / "SKILL.md").is_file() for name in skills))
            agents = list((out / "com.github.copilot" / "agents").glob("*.agent.md"))
            rules = list((out / "com.github.copilot" / "rules").glob("*.instructions.md"))
            self.assertEqual((10, 2), (len(agents), len(rules)))
            agent_dir = out / "com.github.copilot" / "agents"
            self.assertFalse((agent_dir / "frontend-implementer.agent.md").exists())
            self.assertFalse((agent_dir / "frontend-verifier.agent.md").exists())
            design_check = (agent_dir / "frontend-design-validator.agent.md").read_text(encoding="utf-8")
            profile = yaml.safe_load(design_check.split("---", 2)[1])
            self.assertEqual(["read", "search"], profile["tools"])
            self.assertIs(True, profile["disable-model-invocation"])
            self.assertIn("frontend-api-analysis", skills)
            implementation = (agent_dir / "frontend-implementation.agent.md").read_text(encoding="utf-8")
            impl_profile = yaml.safe_load(implementation.split("---", 2)[1])
            self.assertEqual(["read", "search", "execute"], impl_profile["tools"])
            self.assertIs(True, impl_profile["disable-model-invocation"])
            self.assertNotRegex(implementation, r"(?m)^(target|agents|model):|runSubagent")
            self.assertIn("implementation.py", implementation)
            self.assertIn("reviewHandoff", implementation)
            self.assertNotIn("source-review", implementation)
            reviewer = (agent_dir / "frontend-reviewer.agent.md").read_text(encoding="utf-8")
            self.assertIn("tools: [read, search]", reviewer)
            for template in ("task-reviewer-prompt.md", "re-review-prompt.md"):
                self.assertIn(template, reviewer)
            for role in ("review", "reviewer", "security-reviewer", "review-validator"):
                text = (agent_dir / f"frontend-{role}.agent.md").read_text(encoding="utf-8")
                self.assertNotRegex(text, r"(?m)^(target|agents|model):|runSubagent|review-dispatcher")
                if role == "review":
                    self.assertIn("review_dispatch.py", text)
                elif role != "reviewer":
                    self.assertIn("tools: []", text)
            self.assertTrue({"plugin.json", "skills", "com.github.copilot"}.issubset({path.name for path in out.iterdir()}))
            self.assertFalse(list(out.rglob("__pycache__")))
            for agent in agents:
                for target in re.findall(r"\]\((\.\./[^)#]+)", agent.read_text(encoding="utf-8")):
                    self.assertTrue((agent.parent / target).exists(), f"{agent.name}: {target}")
            self.assertEqual([], cli.validate_relative_links(out))
            self.assertEqual([], cli.validate_catalog(out, cli.load_plugin("frontend")[0], ROOT / "domains" / "frontend"))

    def test_staged_commit_message_returns_ordered_candidates(self) -> None:
        text = (ROOT / "shared" / "skills" / "staged-commit-message" / "SKILL.md").read_text(encoding="utf-8")
        for required in (
            "Output at least five English candidates by default",
            "Before the candidates, provide a short explanation in the user's language",
            "Why these candidates",
            "Commit candidates",
            "Keep every candidate to one line and order them from simple to detailed",
            "1. **Simple**",
            "5. **Most detailed**",
        ):
            self.assertIn(required, text)
        self.assertNotIn("Output exactly one English line", text)

    def test_skill_creator_resumable_loop_and_holdout_blinding(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            eval_path = temp_path / "eval.json"
            state_path = temp_path / "state.json"
            eval_path.write_text(
                json.dumps(
                    [
                        {"query": "review staged frontend diff", "should_trigger": True},
                        {"query": "audit branch UI changes", "should_trigger": True},
                        {"query": "write a poem", "should_trigger": False},
                        {"query": "explain DNS", "should_trigger": False},
                    ]
                ),
                encoding="utf-8",
            )
            run(
                sys.executable,
                str(SKILL_CREATOR / "run_loop.py"),
                "init",
                "--eval-set",
                str(eval_path),
                "--skill-path",
                str(ROOT / "workflows" / "review" / "skills" / "staged-review-workflow"),
                "--state",
                str(state_path),
                "--holdout",
                "0.5",
            )
            state = json.loads(state_path.read_text(encoding="utf-8"))
            expected = {item["query"]: item["should_trigger"] for item in state["eval_set"]}

            for split in ("train", "test"):
                observations = [
                    {
                        "query": query,
                        "selected_skill": state["skill_name"] if expected[query] else None,
                        "reason": "fixture",
                    }
                    for query in state[f"{split}_queries"]
                ]
                observations_path = temp_path / f"{split}.json"
                observations_path.write_text(json.dumps(observations), encoding="utf-8")
                run(
                    sys.executable,
                    str(SKILL_CREATOR / "run_loop.py"),
                    "score",
                    "--state",
                    str(state_path),
                    "--split",
                    split,
                    "--observations",
                    str(observations_path),
                )

            prompt_path = temp_path / "optimizer.md"
            run(
                sys.executable,
                str(SKILL_CREATOR / "run_loop.py"),
                "prompt",
                "--state",
                str(state_path),
                "--output",
                str(prompt_path),
            )
            prompt = prompt_path.read_text(encoding="utf-8")
            for query in state["test_queries"]:
                self.assertNotIn(query, prompt)

            report_path = temp_path / "report.html"
            run(
                sys.executable,
                str(SKILL_CREATOR / "generate_report.py"),
                str(state_path),
                "--output",
                str(report_path),
            )
            self.assertIn("Best Score", report_path.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "bash and git are required")
    def test_sdd_helpers_capture_tracked_and_untracked_worktree_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            run("git", "init", "-q", cwd=repo)
            run("git", "config", "user.email", "test@example.invalid", cwd=repo)
            run("git", "config", "user.name", "Test", cwd=repo)
            (repo / "plan.md").write_text("# Plan\n\n## Task 1: change files\n\nEdit app.txt and add new.txt.\n", encoding="utf-8")
            (repo / "app.txt").write_text("before\n", encoding="utf-8")
            run("git", "add", "plan.md", "app.txt", cwd=repo)
            run("git", "commit", "-qm", "initial", cwd=repo)
            base = run("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
            (repo / "app.txt").write_text("after\n", encoding="utf-8")
            (repo / "new.txt").write_text("new content\n", encoding="utf-8")

            run("bash", (SDD / "sdd-workspace").as_posix(), "plan.md", cwd=repo)
            run("bash", (SDD / "task-brief").as_posix(), "plan.md", "1", cwd=repo)
            run("bash", (SDD / "review-package").as_posix(), "plan.md", base, "WORKTREE", cwd=repo)

            workspace = repo / ".copilot-workflows" / "sdd" / "plan"
            self.assertTrue((workspace / "task-1-brief.md").is_file())
            packages = list(workspace.glob("review-*.diff"))
            self.assertEqual(1, len(packages))
            review = packages[0].read_text(encoding="utf-8")
            self.assertIn("+after", review)
            self.assertIn("+new content", review)

            empty_range = subprocess.run(
                ["bash", (SDD / "review-package").as_posix(), "plan.md", base, base],
                cwd=repo, capture_output=True,
            )
            self.assertEqual(3, empty_range.returncode, empty_range.stderr.decode("utf-8"))
            unrelated = run("git", "commit-tree", "HEAD^{tree}", "-m", "unrelated root", cwd=repo).stdout.strip()
            unrelated_range = subprocess.run(
                ["bash", (SDD / "review-package").as_posix(), "plan.md", base, unrelated],
                cwd=repo, capture_output=True,
            )
            self.assertEqual(3, unrelated_range.returncode, unrelated_range.stderr.decode("utf-8"))

    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "bash and git are required")
    def test_sdd_workspace_disambiguates_plan_names(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            run("git", "init", "-q", cwd=repo)
            base = repo / ".copilot-workflows" / "sdd"
            base.mkdir(parents=True)
            ignore = base / ".gitignore"
            ignore.write_text("# keep local policy\n*.tmp\n", encoding="utf-8")
            for parent in ("alpha", "beta"):
                (repo / parent).mkdir()
                (repo / parent / "plan.md").write_text("# Plan\n", encoding="utf-8")
            helper = (SDD / "sdd-workspace").as_posix()
            first = run("bash", helper, "alpha/plan.md", cwd=repo).stdout.strip()
            second = run("bash", helper, "beta/plan.md", cwd=repo).stdout.strip()
            self.assertNotEqual(first, second)
            self.assertEqual(first, run("bash", helper, "alpha/../alpha/plan.md", cwd=repo).stdout.strip())
            self.assertEqual("# keep local policy\n*.tmp\n", ignore.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
