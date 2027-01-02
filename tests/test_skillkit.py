from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from skillkit import cli


class SkillkitTests(unittest.TestCase):
    def test_implementation_runs_from_relocated_frontend_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            plugin = cli.build_plugin("frontend", root / "relocated plugin")
            skill = plugin / "skills/incremental-implementation"
            scripts = skill / "scripts"
            result = subprocess.run(
                [sys.executable, "-B", str(scripts / "implementation.py"), "plan",
                 str(skill / "references/plan.example.json")],
                cwd=root, capture_output=True, check=True)
            self.assertEqual("preview_only", json.loads(result.stdout)["status"])
            # Import in a fresh interpreter so source-checkout imports cannot mask missing plugin files.
            probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import implementation as engine
import implementation_orders as orders
import implementation_source as source
import implementation_preferences as preferences
plugin = Path(sys.argv[2])
assert Path(preferences.__file__).resolve().parent == Path(sys.argv[1])
sys.path.insert(0, str(plugin / 'skills/staged-review-workflow/scripts'))
import review_dispatch as review
sys.path.insert(0, str(plugin / 'skills/frontend-design-workflow/scripts'))
import design_dispatch as design
import implementation_workers as workers
import copilot.picker
assert Path(copilot.picker.__file__).resolve() == plugin / 'runtime/copilot/picker.py'
assert design.pick_roles is workers.pick_roles is review.pick_roles is copilot.picker.pick_roles
assert source.allowed_roles is preferences.allowed_roles
assert Path(review.__file__).resolve().is_relative_to(plugin)
assert review.plugin_roles(plugin)[0] == 'Frontend'
assert engine.DESIGN.is_relative_to(plugin) and engine.DESIGN.is_file()
assert (orders.SOURCE / 'check.mjs').is_file()
"""
            subprocess.run([sys.executable, "-B", "-c", probe, str(scripts), str(plugin)], cwd=root, check=True)
            agents = plugin / "com.github.copilot/agents"
            coordinator = agents / "frontend-implementation.agent.md"
            self.assertTrue(coordinator.is_file())
            self.assertFalse((agents / "frontend-implementer.agent.md").exists())
            self.assertFalse((agents / "frontend-verifier.agent.md").exists())
            (scripts / "implementation_paths.py").unlink()
            coordinator.write_text(coordinator.read_text(encoding="utf-8") + "\nagent/runSubagent\n", encoding="utf-8")
            config, domain = cli.load_plugin("frontend")
            errors = cli.validate_catalog(plugin, config, domain)
            self.assertTrue(any("implementation_paths.py" in error for error in errors))
            self.assertTrue(any("Frontend Implementation" in error for error in errors))

    def test_single_runtime_in_each_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            for name in ("frontend", "backend"):
                plugin = cli.build_plugin(name, Path(temp) / name)
                picker = plugin / "runtime/copilot/picker.py"
                self.assertEqual([picker], list(plugin.rglob("picker.py")))
                self.assertFalse(list(plugin.rglob("review_acp.py")))
                picker.write_text("# stale", encoding="utf-8")
                (picker.parent / "scheduler.py").unlink()
                errors = "\n".join(cli.validate_catalog(plugin, *cli.load_plugin(name)))
                self.assertIn("picker.py", errors)
                self.assertIn("scheduler.py", errors)

    def test_workflow_selection_and_source_locations(self):
        frontend, domain = cli.load_plugin("frontend")
        backend, _ = cli.load_plugin("backend")
        self.assertEqual(["design", "implementation", "review"], frontend["workflows"])
        self.assertEqual(["review"], backend["workflows"])
        skills = cli.tracked_skills(frontend, domain)
        for package, slug in (("design", "frontend-design-workflow"),
                              ("design", "frontend-api-analysis"),
                              ("implementation", "incremental-implementation")):
            self.assertEqual(ROOT / "workflows" / package / "skills" / slug, skills[slug])
        self.assertNotIn("staged-review-workflow", skills)
        self.assertEqual([], cli.sync_check("frontend"))

    def test_review_routing_names_match_installed_workers_in_both_modes(self):
        modes = ("staged-review-workflow", "branch-review-workflow")
        with tempfile.TemporaryDirectory() as temp:
            agent_ids = set()
            for plugin in cli.plugin_names("all"):
                with self.subTest(plugin=plugin):
                    output = cli.build_plugin(plugin, Path(temp) / "獨立 安裝" / plugin)
                    config, _ = cli.load_plugin(plugin)
                    title = config["domain"]["title"]
                    self.assertNotIn("requiredExtension", config)
                    agents = output / "com.github.copilot" / "agents"
                    for role in ("review", "reviewer", "security-reviewer", "review-validator"):
                        agent_id = f"{plugin}-{role}"
                        self.assertNotIn(agent_id, agent_ids)
                        agent_ids.add(agent_id)
                        text = (agents / f"{agent_id}.agent.md").read_text(encoding="utf-8")
                        self.assertIn(f"name: {agent_id.title().replace('-', ' ')}\n", text)
                        if role != "review":
                            self.assertIn(f'role_probe set to "{agent_id}"', text)
                    for mode in modes:
                        script = output / "skills" / mode / "scripts" / "review_dispatch.py"
                        result = subprocess.run([sys.executable, "-B", "-S", str(script), "--help"],
                                                cwd=temp, capture_output=True, text=True, encoding="utf-8")
                        self.assertEqual(0, result.returncode, result.stderr)
                        for command in ("doctor", "run-stage", "models"):
                            self.assertIn(command, result.stdout)
                        entry = (script.parents[1] / "SKILL.md").read_text(encoding="utf-8")
                        self.assertIn("review_dispatch.py models", entry)
                    staged, branch = (
                        (output / "skills" / mode / "references" / "skill-routing.md").read_text(encoding="utf-8")
                        for mode in modes
                    )
                    self.assertEqual(staged, branch)
                    branch_dir = output / "skills" / modes[1]
                    for rel in ("templates/subagent-prompt.md", "templates/final-report.md", "references/research-notes.md"):
                        source = ROOT / "workflows" / "review" / "skills" / modes[1] / rel
                        self.assertEqual((branch_dir / rel).read_text(encoding="utf-8"),
                                         cli.render_template(source.read_text(encoding="utf-8"), plugin, title))
                    self.assertTrue((branch_dir / "scripts/review_snapshot.py").is_file())
                    self.assertNotIn("{{Domain}}", staged)
                    self.assertNotIn("{{domain}}", staged)
                    for role in ("Reviewer", "Security Reviewer", "Review Validator"):
                        name = f"{title} {role}"
                        self.assertIn(f"`{name}`", staged)
                        self.assertIn(name, config["expected"]["workers"])

    def test_picker_visibility_rejects_exposed_workers_and_hidden_coordinators(self):
        with tempfile.TemporaryDirectory() as temp:
            output = cli.build_plugin("frontend", Path(temp) / "frontend")
            config, root = cli.load_plugin("frontend")
            agents = output / "com.github.copilot/agents"
            for agent_id, flag in (("frontend-design-validator", ""),
                                   ("frontend-reviewer", "user-invocable: true"),
                                   ("vscode-skill-creator", "user-invocable: false")):
                path = agents / f"{agent_id}.agent.md"
                text = path.read_text(encoding="utf-8")
                if agent_id == "vscode-skill-creator":
                    text = text.replace("---", "---\n" + flag, 1)
                else:
                    text = text.replace("user-invocable: false", flag)
                path.write_text(text, encoding="utf-8")
            errors = cli.validate_catalog(output, config, root)
            for name in ("Frontend Design Validator", "Frontend Reviewer", "VS Code Skill Creator"):
                self.assertIn(f"Invalid agent picker visibility: {name}", errors)

    def test_cli_rejects_ambiguous_agents_unsafe_tools_and_missing_engine(self):
        with tempfile.TemporaryDirectory() as temp:
            output = cli.build_plugin("backend", Path(temp) / "backend")
            config, root = cli.load_plugin("backend")
            self.assertEqual([], cli.validate_catalog(output, config, root))
            agents = output / "com.github.copilot" / "agents"
            reviewer = agents / "backend-reviewer.agent.md"
            text = reviewer.read_text(encoding="utf-8")
            (agents / "another.md").write_text(text, encoding="utf-8")
            (agents / "shadow.agent.md").write_text(text.replace("Backend Reviewer", "backend-reviewer"), encoding="utf-8")
            reviewer.write_text(text.replace("tools: [read, search]", "tools: [read, execute]"), encoding="utf-8")
            validator = agents / "backend-review-validator.agent.md"
            validator.rename(agents / "alias.agent.md")
            (output / "skills" / "branch-review-workflow" / "scripts" / "review_dispatch.py").unlink()
            config["requiredExtension"] = {}
            errors = "\n".join(cli.validate_catalog(output, config, root))
            for diagnostic in ("another.md", "Ambiguous CLI agent selector", "Backend Reviewer", "Backend Review Validator",
                               "review_dispatch.py", "requiredExtension"):
                self.assertIn(diagnostic, errors)

    def test_links_reject_existing_target_outside_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plugin = root / "plugin"
            plugin.mkdir()
            (root / "outside.md").write_text("exists", encoding="utf-8")
            (plugin / "test.md").write_text("[outside](../outside.md)", encoding="utf-8")
            self.assertIn("outside plugin", cli.validate_relative_links(plugin)[0])

    def test_local_source_check_does_not_claim_upstream_checked(self):
        with patch.object(cli, "sync_check", return_value=[]), redirect_stdout(StringIO()) as output:
            self.assertEqual(0, cli.sources_main(["check", "--plugin", "frontend"]))
        self.assertIn("upstream not checked", output.getvalue())

    def test_catalog_rejects_missing_workflow_and_broken_agent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agents = root / "com.github.copilot" / "agents"
            agents.mkdir(parents=True)
            (agents / "worker.agent.md").write_text("---\nname: Example Worker\ndescription: Worker\ntools: [agent]\nagents: []\nuser-invocable: true\n---\nBody\n", encoding="utf-8")
            config = {"expected": {"workflows": ["missing-workflow"], "workers": ["Example Worker"]}}
            errors = cli.validate_catalog(root, config, root)
            self.assertTrue(any("Missing workflow" in error for error in errors))
            self.assertTrue(any("Invalid worker permissions" in error for error in errors))

    def test_remote_comparison_uses_pinned_commit_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "upstream"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            (repo / "skills" / "sample").mkdir(parents=True)
            (repo / "skills" / "sample" / "SKILL.md").write_text("upstream\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "fixture"], check=True)
            revision = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            domain = root / "domain"
            skill = domain / "skills" / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("local\n", encoding="utf-8")
            (domain / "sources.json").write_text(json.dumps({"sample": {"source": str(repo), "commit": revision, "path": "skills/sample", "license": "MIT", "local_adaptations": "fixture"}}), encoding="utf-8")
            with patch.object(cli, "load_plugin", return_value=({}, domain)), redirect_stdout(StringIO()) as output:
                self.assertEqual([], cli.sync_remote("test"))
            self.assertIn("-upstream", output.getvalue())
            self.assertIn("+local", output.getvalue())
            self.assertEqual("local\n", (skill / "SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
