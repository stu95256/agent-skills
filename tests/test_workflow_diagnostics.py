import contextlib
import io
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared/runtime"))
from copilot import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_cli_failures_create_separate_logs(self):
        root = Path(__file__).resolve().parents[1]
        scripts = [
            ("design", "workflows/design/skills/frontend-design-workflow/scripts/design_dispatch.py",
             ["validate", "--packet", "missing-secret-packet", "--model", "private-model"]),
            ("implementation", "scripts/implementation.py", ["doctor", "--repo", "missing-secret-repo"]),
            ("review", "workflows/review/skills/staged-review-workflow/scripts/review_dispatch.py",
             ["run-stage", "--plan", "missing-secret-plan", "--plugin-dir", "missing-secret-plugin"]),
        ]
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, AGENT_SKILLS_LOG_DIR=directory)
            for workflow, script, args in scripts:
                result = subprocess.run([sys.executable, str(root / script), *args], cwd=root,
                                        env=env, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stderr)
                raw = next(Path(directory).glob(workflow + "-*.jsonl")).read_text()
                records = [json.loads(line) for line in raw.splitlines()]
                self.assertEqual(records[0]["workflow"], workflow)
                self.assertEqual(records[-1]["status"], "error")
                self.assertNotIn("secret", raw)
                self.assertNotIn("private-model", raw)

    def test_records_status_without_arguments_or_exception_message(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"AGENT_SKILLS_LOG_DIR": directory}):
            @diagnostics.logged("design", {"validate"})
            def run(argv):
                try:
                    raise ValueError("private payload")
                except ValueError as exc:
                    diagnostics.event("blocked", error_type=type(exc).__name__)
                return 1
            self.assertEqual(run(["validate", "private argument"]), 1)
            raw = next(Path(directory).glob("*.jsonl")).read_text()
            records = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual([row["event"] for row in records], ["start", "blocked", "finish"])
            self.assertEqual(records[0]["command"], "validate")
            self.assertEqual(records[-1]["exit_code"], 1)
            self.assertNotIn("private", raw)

    def test_unexpected_failure_is_reraised_and_recorded(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"AGENT_SKILLS_LOG_DIR": directory}):
            @diagnostics.logged("review", {"doctor"})
            def run(argv):
                raise RuntimeError("sensitive")
            with self.assertRaises(RuntimeError):
                run(["doctor"])
            raw = next(Path(directory).glob("*.jsonl")).read_text()
            self.assertEqual(json.loads(raw.splitlines()[-1])["error_type"], "RuntimeError")
            self.assertNotIn("sensitive", raw)

    def test_unwritable_log_does_not_stop_workflow(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "file"
            path.touch()
            with patch.dict(os.environ, {"AGENT_SKILLS_LOG_DIR": str(path)}), contextlib.redirect_stderr(io.StringIO()) as err:
                @diagnostics.logged("review", {"doctor"})
                def run(argv):
                    return 0
                self.assertEqual(run(["doctor"]), 0)
                self.assertIn("unavailable", err.getvalue())
