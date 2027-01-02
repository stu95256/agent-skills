"""Offline subprocess tests. No installed CLI, credentials or network required."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from review_byok_fixture import configure_byok, set_efforts

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared/runtime"))
from copilot import scheduler as cli, provider as providers, runtime, worker, usage as accounting


class CopilotTests(unittest.TestCase):
    def test_snapshot_rejects_unapproved_or_incomplete_calls(self):
        request = dict(toolCallId="one", name="snapshot-read", mcpServerName="snapshot",
                       mcpToolName="read", arguments=dict(path="store.ts", side="new", start=1, end=2))
        start = dict(type="tool.execution_start", data=dict(request, toolName="snapshot-read"))
        complete = dict(type="tool.execution_complete", data=dict(toolCallId="one", success=True,
                        result=dict(content='{"error":"unavailable"}')))
        def message(**changes):
            return dict(type="assistant.message", data=dict(toolRequests=[dict(request, **changes)]))
        for events in ([message(mcpServerName="other")], [message(mcpToolName="shell")],
                       [message(), start], [message(), start, start], [start], [complete],
                       [message(), start, dict(type="tool.execution_complete", data=dict(
                           toolCallId="one", success=True, result=dict(content='{"evidence_id":"forged"}')))]):
            with self.assertRaises(ValueError):
                accounting.snapshot_calls(events)
        stream = [message(), start, complete, dict(type="assistant.message", data=dict(content="done")),
                  dict(type="result", sessionId="test", exitCode=0)]
        attempt = dict(stdout=b"\n".join(json.dumps(e).encode() for e in stream),
                       usage=dict.fromkeys(accounting.METRICS), actualModel=None)
        with self.assertRaisesRegex(ValueError, "tool use"):
            accounting._parse(attempt, self.root, "local/test-model")
        accounting._parse(attempt, self.root, "local/test-model", snapshot=True)
        self.assertEqual(attempt["raw"], "done")
        self.assertNotIn("evidence_id", attempt["snapshotCalls"][0])

    def test_provider_binding_for_bare_usage(self):
        for selected, observed, valid in (("local/demo", "demo", True), ("other/demo", "demo", False),
                                          (None, "demo", False), ("local/demo", "other", False)):
            events = [
                dict(type="session.start", data=dict(sessionId="abc", selectedModel=selected)),
                dict(type="assistant.message", data=dict(content="ok")),
                dict(type="session.shutdown", data=dict(modelMetrics={observed: {}})),
                dict(type="result", sessionId="abc", exitCode=0),
            ]
            attempt = dict(stdout=b"\n".join(json.dumps(e).encode() for e in events),
                           usage=dict.fromkeys(accounting.METRICS), actualModel=None)
            if valid:
                accounting._parse(attempt, self.root, "local/demo")
                self.assertEqual(attempt["actualModel"], "local/demo")
            else:
                with self.assertRaises(ValueError):
                    accounting._parse(attempt, self.root, "local/demo")

    def setUp(self):
        self.config = configure_byok(self, "test-model")
        tmp = tempfile.TemporaryDirectory(prefix="審查 offline ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.command = [sys.executable, str(Path(__file__).resolve().with_name("fake_copilot.py"))]
        self.job = {"id": "a", "model": "local/test-model", "agentId": "backend-reviewer",
                    "prompt": '{"record":{"ok":true}}', "attempts": []}

    def dispatch(self, mode="success", jobs=None, args=(), **options):
        command = options.pop("command", self.command + ["--fake-mode", mode, *args])
        options.setdefault("launch_interval", 0)
        return cli.run_jobs(jobs or [self.job], plugin_dir=self.root, work_dir=self.root,
                            command=command, **options)

    def test_cli_receives_exact_stdin_scoped_flags_and_fresh_home_per_job(self):
        prompt = "你好 $(exit) %PATH% " * 5000 + '\n{"record":{}}'
        jobs = [dict(self.job, id=i, prompt=prompt, pluginDir=self.root / i) for i in ("a", "b")]
        with patch.dict(os.environ, {"COPILOT_CUSTOM_INSTRUCTIONS_DIRS": "/old",
                                     "COPILOT_PKG_CACHE_HOME": "/old", "COPILOT_CACHE_HOME": "/old",
                                     "GIT_DIR": "/old", "TEST_SECRET": "secret"}):
            results = self.dispatch("inspect", jobs)
        seen = []
        for job, result in zip(jobs, results):
            self.assertEqual("returned", result["status"], result.get("error"))
            payload = json.loads(result["attempts"][0]["raw"])
            self.assertEqual(prompt, payload["prompt"])
            self.assertEqual([], payload["inherited"])
            if sys.platform.startswith("linux"):
                cache = Path(payload["packageCache"])
                self.assertEqual(cache, self.config.parents[1] / ".cache/agent-skills/copilot")
                self.assertTrue((cache / "pkg").is_dir())
                self.assertFalse(cache.is_relative_to(self.root))
                self.assertEqual(cache.stat().st_mode & 0o077, 0)
            else:
                self.assertIsNone(payload["packageCache"])
            self.assertEqual([], [a for a in payload["argv"] if a.startswith(
                ("-p", "--prompt", "--resume", "--continue", "--fleet", "--allow", "--yolo"))])
            self.assertIn("--agent=" + job["agentId"], payload["argv"])
            self.assertIn("--model=" + job["model"], payload["argv"])
            self.assertIn("--plugin-dir=" + str(job["pluginDir"]), payload["argv"])
            self.assertIn("--available-tools=view", payload["argv"])
            self.assertIn("--sync-session=off", payload["argv"])
            self.assertIn("--deny-tool=read,write,shell,url,memory", payload["argv"])
            for name in ("home", "copilot", "cwd"):
                self.assertTrue(Path(payload[name]).is_relative_to(self.root))
                self.assertFalse(Path(payload[name]).exists())
            seen.append(payload["cwd"])
        self.assertNotEqual(*seen)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux shared package cache")
    def test_package_cache_survives_workers_without_sharing_session_files(self):
        with tempfile.TemporaryDirectory() as first:
            env = providers._environment(Path(first), self.job)
            package = Path(env["COPILOT_PKG_CACHE_HOME"]) / "pkg" / "fixture"
            package.write_bytes(b"cached")
        with tempfile.TemporaryDirectory() as second:
            probe = providers._base_environment(Path(second))
            self.assertEqual(probe["COPILOT_PKG_CACHE_HOME"], str(package.parents[1]))
            self.assertEqual(package.read_bytes(), b"cached")
            self.assertNotIn("COPILOT_CACHE_HOME", probe)
            self.assertFalse(Path(env["COPILOT_PROVIDERS_CONFIG"]).exists())
            self.assertNotEqual(env["COPILOT_HOME"], probe["COPILOT_HOME"])

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_reject_untrusted_package_cache(self):
        cache = self.config.parents[1] / ".cache"
        cache.mkdir(exist_ok=True)
        cache.chmod(0o777)
        with self.assertRaisesRegex(ValueError, "unsafe Copilot"):
            providers._package_cache()
        cache.chmod(0o700)
        (cache / "agent-skills").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "unsafe Copilot"):
            providers._package_cache()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux dispatcher lock")
    def test_package_probe_releases_lock_on_failure(self):
        import fcntl
        cache = providers._package_cache()
        fd = os.open(cache, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        with self.assertRaisesRegex(ValueError, "probe failed"):
            with runtime._package_probe(cache):
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                raise ValueError("probe failed")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_strict_events_and_non_transient_failures_are_never_retried(self):
        for mode in ("empty", "malformed", "duplicate", "ambiguous", "truncated", "length",
                     "only-delta", "wrong-delta", "nested",
                     "bad-result", "bad-exit", "wrong-session", "switched", "model", "auth", "tool", "subagent"):
            with self.subTest(mode=mode):
                result, = self.dispatch(mode)
                self.assertEqual("failed", result["status"], mode)
                attempt, = result["attempts"]
                self.assertTrue(attempt["error"])
                self.assertIsInstance(attempt["stdout"], bytes)
                self.assertIsInstance(attempt["stderr"], bytes)
        for data in ("", "  "):
            result, = self.dispatch(jobs=[dict(self.job, prompt=json.dumps({"raw": data}))])
            self.assertEqual("failed", result["status"])

    def test_raw_usage_missing_fields_and_isolated_session_file(self):
        raw = " \r\n範例\u2028完成 \t"
        job = dict(self.job, prompt=json.dumps({"raw": raw}))
        for mode, expected in (("success", (30, 10, 5, 500)), ("saved", (20, 4, 8, 1234)),
                               ("delta", (20, 4, 8, 1234)),
                               ("missing-usage", (None, None, None, None))):
            with self.subTest(mode=mode):
                result, = self.dispatch(mode, [job])
                self.assertEqual("returned", result["status"], result.get("error"))
                attempt, = result["attempts"]
                self.assertEqual(raw, attempt["raw"])
                self.assertTrue(attempt["sessionId"])
                self.assertEqual("local/test-model" if expected[0] else None, attempt["actualModel"])
                self.assertEqual(expected, tuple(attempt["usage"][k] for k in
                                                 ("input_tokens", "output_tokens", "cached_tokens", "nano_aiu")))
                self.assertIsNone(attempt["usage"]["ai_credits"])
                self.assertGreater(attempt["duration_seconds"], 0)

    def test_saved_usage_reconciles_model_and_never_double_counts(self):
        folder = self.root / "session-state" / "test"
        folder.mkdir(parents=True)
        usage = dict(type="assistant.usage", data=dict(model="requested", inputTokens=7))
        message = dict(type="assistant.message", data={"content": "complete"})
        terminal = dict(type="result", sessionId="test", exitCode=0)
        def parse(rows, saved):
            (folder / "events.jsonl").write_text(json.dumps(saved), encoding="utf8")
            attempt = dict(stdout="\n".join(map(json.dumps, rows)).encode(), actualModel=None,
                           usage=dict.fromkeys(accounting.METRICS))
            accounting._parse(attempt, self.root, "requested")
            return attempt
        for rows in ([message, terminal], [message, usage, terminal]):
            self.assertEqual(7, parse(rows, usage)["usage"]["input_tokens"])
            with self.assertRaisesRegex(ValueError, "model"):
                parse(rows, dict(type="assistant.usage", data=dict(model="unexpected")))

    def test_provider_values_do_not_change_worker_output(self):
        config = json.loads(self.config.read_bytes())
        raw = '{"note":"none of the checks failed"}'
        for value in ("none", "checks"):
            with self.subTest(value=value):
                config["providers"][0]["apiKey"] = value
                self.config.write_text(json.dumps(config))
                result, = self.dispatch(jobs=[dict(self.job, prompt=json.dumps({"raw": raw}))])
                self.assertEqual("returned", result["status"], result.get("error"))
                attempt, = result["attempts"]
                self.assertEqual(raw, attempt["raw"])
                self.assertIn(value.encode(), attempt["stdout"])

    def test_byok_requires_private_path_and_pinned_static_provider(self):
        config = self.root / ".copilot/providers.json"
        config.parent.mkdir()
        provider = {"name": "external", "type": "anthropic", "baseUrl": "https://example.invalid",
                    "apiKey": "FAKE_KEY_MUST_NOT_LEAK"}
        model = "external/test"
        def write():
            config.write_bytes(json.dumps({"providers": [provider],
                                           "models": [{"provider": "external", "id": "test"}]}).encode())
            config.chmod(0o600)
        write()
        with patch.object(Path, "home", return_value=self.root), patch.dict(os.environ, {
                "COPILOT_GITHUB_TOKEN": "fake-test-credential",
                "COPILOT_PROVIDERS_CONFIG": str(config), "REVIEW_BYOK": ""}):
            with self.assertRaisesRegex(ValueError, "provider/id"):
                providers.provider_identity("github-model")
            with self.assertRaises(ValueError):
                providers.provider_identity(model, [self.root])
            with self.assertRaises(ValueError):
                providers.provider_identity("external/not-listed")
            with patch.dict(os.environ, {"COPILOT_PROVIDERS_CONFIG": "relative/path"}):
                with self.assertRaises(ValueError):
                    providers.provider_identity(model)
            if os.name != "nt":
                config.chmod(0o644)
                with self.assertRaises(ValueError):
                    providers.provider_identity(model)
                config.chmod(0o600)
            job = dict(self.job, model=model, providerSha256=providers.provider_identity(model))
            result, = self.dispatch("inspect", [job])
            self.assertEqual("returned", result["status"], result.get("error"))
            isolated = json.loads(result["attempts"][0]["raw"])
            self.assertEqual("true", isolated["offline"])
            copied = Path(isolated["provider"])
            self.assertNotEqual(config, copied)
            self.assertFalse(copied.exists())
            self.assertNotIn("fake-test-credential", repr(result))
            provider["baseUrl"] = "https://other.invalid"
            write()
            drift, = self.dispatch(jobs=[job])
            self.assertEqual("failed", drift["status"])
            self.assertIsNone(drift["attempts"][0]["exitCode"])
            provider["command"] = "untrusted"
            write()
            with self.assertRaises(ValueError):
                providers.provider_identity(model)

    def test_effort_flag_only_for_supported_explicit_level(self):
        set_efforts(self.config, **{"test-model": ["low", "high"]})
        for level in ("default", "high"):
            result, = self.dispatch("inspect", [dict(self.job, effort=level)])
            argv = json.loads(result["attempts"][0]["raw"])["argv"]
            flags = [flag for flag in argv if flag.startswith("--reasoning-effort")]
            self.assertEqual([] if level == "default" else ["--reasoning-effort=high"], flags)
        selected = providers._provider(self.job["model"])["models"][0]
        self.assertEqual(json.loads(self.config.read_bytes())["models"][0], selected)

    def test_move_between_http_providers_without_endpoint_rules(self):
        data = json.loads(self.config.read_bytes())
        for url in ("http://internal.invalid/cline", "http://second.invalid:9182", "https://proxy.invalid/v1"):
            data["providers"][0]["baseUrl"] = url
            self.config.write_text(json.dumps(data))
            job = dict(self.job, providerSha256=providers.provider_identity(self.job["model"]))
            with tempfile.TemporaryDirectory() as directory:
                env = providers._environment(Path(directory), job)
                copied = json.loads(Path(env["COPILOT_PROVIDERS_CONFIG"]).read_bytes())
                self.assertEqual(url, copied["providers"][0]["baseUrl"])

    def test_failure_to_start_is_recorded_once(self):
        result, = self.dispatch(command=[str(self.root / "missing")])
        self.assertEqual("failed", result["status"])
        attempt, = result["attempts"]
        self.assertIsNone(attempt["exitCode"])

    def test_transient_failure_releases_capacity_and_preserves_attempts(self):
        for mode in ("rate", "rate-event", "busy"):
            with self.subTest(mode=mode), patch.object(cli, "RATE_DELAY", .2), patch.object(cli, "RETRY_DELAY", .2):
                order = []
                jobs = [dict(self.job, id=s) for s in ("a", "b")]
                results = self.dispatch(mode, jobs, args=["--fail-once", str(self.root / mode)],
                                        max_concurrency=1, on_start=lambda job, n: order.append((job["id"], n)))
                self.assertEqual([("a", 1), ("b", 1), ("a", 2)], order)
                self.assertEqual(["returned", "returned"], [r["status"] for r in results])
                first, second = results[0]["attempts"]
                self.assertEqual(mode.startswith("rate"), first["rateLimited"])
                self.assertEqual(2, second["number"])

    def test_retry_exhaustion_and_previous_budget(self):
        with patch.object(cli, "RATE_DELAY", .01):
            prior = [{"number": 1, "status": "error", "rateLimited": True}]
            result, = self.dispatch("rate", [dict(self.job, attempts=prior)])
            self.assertEqual("failed", result["status"])
            self.assertEqual([1, 2, 3], [a["number"] for a in result["attempts"]])
            self.assertEqual(1, len(prior))
            exhausted, = self.dispatch(jobs=[dict(self.job, attempts=result["attempts"])],
                                       on_start=lambda *_: self.fail("exhausted job restarted"))
            self.assertEqual("failed", exhausted["status"])
            single, = self.dispatch("rate", max_retries=0)
            self.assertEqual(1, len(single["attempts"]))

    def test_cancel_while_recording_and_during_cooldown(self):
        for callback in ("on_start", "on_finish"):
            cancel = threading.Event()
            result, = self.dispatch("rate", cancel=cancel, **{callback: lambda *_: cancel.set()})
            self.assertEqual("cancelled", result["status"])
            attempt, = result["attempts"]
            if callback == "on_start":
                self.assertIsNone(attempt["exitCode"])
            else:
                self.assertEqual(1, attempt["exitCode"])

    def test_timeout_and_cancel_while_child_is_not_reading_stdin(self):
        job = dict(self.job, prompt="x" * 1_000_000)
        for interrupt in (True, False):
            cancel = threading.Event()
            timer = threading.Timer(.6, cancel.set)
            if interrupt:
                timer.start()
            try:
                result, = self.dispatch("hang", [job], cancel=cancel, timeout=3 if interrupt else .6)
            finally:
                timer.cancel()
            attempt, = result["attempts"]
            self.assertEqual("cancelled" if interrupt else "timeout", attempt["status"], result.get("error"))
            self.assertIsNotNone(attempt["exitCode"])
            self.assertIn(b"waiting", attempt["stdout"])

    def test_unconfirmed_cleanup_aborts_queued_jobs(self):
        stop = worker._stop
        def uncertain(process):
            stop(process)
            return False
        with patch.object(worker, "_stop", uncertain):
            results = self.dispatch("hang", [self.job, dict(self.job, id="b")], max_concurrency=1, timeout=.2)
        self.assertEqual(["unknown", "cancelled"], [item["status"] for item in results])
        self.assertEqual([], results[1]["attempts"])
        prior = dict(self.job, attempts=results[0]["attempts"])
        blocked, = self.dispatch(jobs=[prior])
        self.assertEqual("unknown", blocked["status"])
        self.assertEqual(1, len(blocked["attempts"]))

    def test_cancellation_stops_descendant_processes(self):
        beat = self.root / "heartbeat"
        cancel = threading.Event()

        def stop_when_started():
            for _ in range(200):
                if beat.exists() and beat.stat().st_size:
                    break
                time.sleep(.02)
            cancel.set()

        thread = threading.Thread(target=stop_when_started)
        thread.start()
        try:
            result, = self.dispatch("hang", cancel=cancel, args=["--heartbeat", str(beat)], timeout=5)
        finally:
            thread.join()
        # An orphan may remain as a zombie in a Linux container whose PID 1
        # does not reap children. Unknown must then retain the dispatch lock.
        self.assertIn(result["status"], ("cancelled", "unknown"))
        size = beat.stat().st_size
        self.assertGreater(size, 0)
        time.sleep(.2)
        self.assertEqual(size, beat.stat().st_size)

    def test_hooks_validate_before_retry_and_abort_on_journal_error(self):
        def invalid(job, attempt):
            attempt.update(status="error", error="identity mismatch")
        result, = self.dispatch(on_finish=invalid)
        self.assertEqual("failed", result["status"])
        self.assertEqual(1, len(result["attempts"]))
        def broken(job, attempt):
            raise OSError("failed to persist")
        results = self.dispatch(jobs=[self.job, dict(self.job, id="b")], max_concurrency=1, on_finish=broken)
        self.assertEqual(["unknown", "cancelled"], [item["status"] for item in results])

    def test_concurrency_cap_order_and_launch_spacing(self):
        jobs = [dict(self.job, id=str(i)) for i in range(4)]
        launches = []
        def launch(*args, **kwargs):
            launches.append(time.monotonic())
            return popen(*args, **kwargs)
        popen = worker.subprocess.Popen
        with patch.object(worker.subprocess, "Popen", launch):
            results = self.dispatch(jobs=jobs, args=["--delay", ".25"], max_concurrency=2, launch_interval=.07)
        self.assertEqual([job["id"] for job in jobs], [r["jobId"] for r in results])
        self.assertEqual(4, len(launches))
        self.assertTrue(all(b - a >= .065 for a, b in zip(launches, launches[1:])))
        intervals = [(datetime.fromisoformat(a["startedAt"]), datetime.fromisoformat(a["endedAt"]))
                     for item in results for a in item["attempts"]]
        peak = max(sum(start <= t < end for start, end in intervals) for t, _ in intervals)
        self.assertEqual(2, peak)

    def test_invalid_settings(self):
        for bad in ({"max_concurrency": 0}, {"max_retries": -1}, {"timeout": float("nan")},
                    {"launch_interval": -1}, {"timeout": 0}):
            with self.assertRaises(ValueError):
                self.dispatch(**bad)
