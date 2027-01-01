"""Scheduling preferences and cross-task worker limits, without a live CLI."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared/runtime"))
from copilot import preferences, scheduler, settings


class DispatchSettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        path = patch.object(settings, "config_path", return_value=self.root / "prefs/dispatch.json")
        path.start()
        self.addCleanup(path.stop)

    def test_preferences_missing_invalid_and_bom(self):
        path = self.root / "review.json"
        self.assertIsNone(preferences.read(path))
        path.write_text('{"profile":"quick"}', encoding="utf-8-sig")
        self.assertEqual(preferences.read(path), {"profile": "quick"})
        for text in ('[]', '{"slots":2,"slots":3}', '{"launch_interval":NaN}', '{'):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                preferences.read(path)
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_replace_failure_preserves_other_workflows_and_cleans_temp(self):
        path = self.root / "review.json"
        other = self.root / "implementation.json"
        preferences.write(path, {"profile": "quick"})
        preferences.write(other, {"slots": 2})
        with patch.object(preferences.os, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            preferences.write(path, {"profile": "deep"})
        self.assertEqual(preferences.read(path), {"profile": "quick"})
        self.assertEqual(preferences.read(other), {"slots": 2})
        self.assertEqual(set(self.root.iterdir()), {path, other})

    def test_role_choices_only_reprompt_invalid_values(self):
        catalog = {"local/one": ["low", "high"]}
        with patch("sys.stdin", StringIO("bad\nhigh\n")), patch("sys.stderr", StringIO()):
            self.assertEqual(preferences.choose_role("role", catalog, current=("local/one", "low")),
                             ("local/one", "low"))
            self.assertEqual(preferences.choose_role("role", catalog, current=("local/one", "stale")),
                             ("local/one", "high"))
            with self.assertRaises(preferences.Cancelled):
                preferences.choose_role("role", catalog)
            with self.assertRaisesRegex(ValueError, "no choices"):
                preferences.choose_role("role", {})

    def test_saved_values_and_temporary_override(self):
        with redirect_stdout(StringIO()):
            settings.main([])
            self.assertFalse(settings.config_path().exists())
            self.assertEqual(settings.resolve(), dict(max_concurrency=6, launch_interval=10))
            settings.main(["--max-concurrency", "unlimited", "--launch-interval", "1.25"])
            settings.main(["--launch-interval", "0.2"])
            self.assertEqual(settings.resolve(1, 0), dict(max_concurrency=1, launch_interval=0))
            self.assertEqual(settings.resolve(), dict(max_concurrency="unlimited", launch_interval=.2))
            settings.main(["--reset"])
            self.assertEqual(settings.resolve(), settings.DEFAULTS)

    def test_plugin_settings_are_shared_by_user(self):
        plugins = Path(__file__).resolve().parents[1] / "plugins"
        env = dict(os.environ, USERPROFILE=str(self.root), HOME=str(self.root))

        def run(domain, *flags):
            script = plugins / domain / "runtime/copilot/settings.py"
            return json.loads(subprocess.check_output([sys.executable, "-B", str(script), *flags],
                                                      cwd=self.root, env=env))

        saved = run("frontend", "--max-concurrency", "1", "--launch-interval", "0.75")
        self.assertTrue(Path(saved["path"]).is_relative_to(self.root))
        self.assertEqual(saved, run("backend"))
        run("backend", "--reset")
        self.assertEqual({"path": saved["path"], **settings.DEFAULTS}, run("frontend"))

    def test_reject_invalid_settings(self):
        for n in [0, -1, True, "auto", 2.5]:
            with self.assertRaises(ValueError):
                settings.resolve(n)
        for seconds in [-1, True, float("inf"), float("nan")]:
            with self.assertRaises(ValueError):
                settings.resolve(launch_interval=seconds)

    def batch(self, count, **options):
        jobs = [dict(id=str(i), attempts=[]) for i in range(count)]
        return scheduler.run_jobs(jobs, plugin_dir=self.root, work_dir=self.root, command=[], **options)

    def test_shared_gate_across_independent_tasks(self):
        gate = scheduler.LaunchGate(2, .04)
        starts = []
        active = set()
        counts = []
        lock = threading.Lock()
        first_pair = threading.Event()

        def invoke(job, attempt, command, plugin, root, timeout, cancel, launch):
            def start():
                with lock:
                    starts.append(time.monotonic())
                    active.add(root)
                    counts.append(len(active))
                    if len(active) == 2:
                        first_pair.set()
            launch(start)
            self.assertTrue(first_pair.wait(3))
            with lock:
                active.remove(root)
            attempt.update(status="returned")

        with patch.object(scheduler, "_invoke", invoke), ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.batch(1, gate=gate), range(4)))
        self.assertEqual(["returned"] * 4, [result[0]["status"] for result in results])
        self.assertEqual(2, max(counts))
        self.assertTrue(all(b - a >= .039 for a, b in zip(starts, starts[1:])))

    def test_unlimited_starts_all_ready_workers(self):
        barrier = threading.Barrier(4, timeout=3)

        def invoke(job, attempt, command, plugin, root, timeout, cancel, launch):
            launch(lambda: True)
            barrier.wait()
            attempt.update(status="returned")

        with patch.object(scheduler, "_invoke", invoke):
            results = self.batch(4, max_concurrency="unlimited", launch_interval=0)
        self.assertEqual(["returned"] * 4, [item["status"] for item in results])
