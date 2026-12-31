"""Offline Copilot tests. Set M4_TEST_CLI for a real binary with a loopback model."""
import json
import io
from contextlib import ExitStack
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from review_byok_fixture import configure_byok, set_efforts

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
import implementation_workers as adapter
import implementation_git as lab


class LocalModel(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][-1]["content"]
        if isinstance(prompt, list):
            prompt = "\n".join(entry.get("text","") for entry in prompt)
        if "One read-only assignment." in prompt:
            from fake_copilot import record
            packet = next(json.JSONDecoder().raw_decode(line)[0] for line in prompt.splitlines()
                          if line.startswith("{") and '"expected"' in line)
            return self.respond(body, json.dumps(record(packet)))
        if "M4_COORDINATOR_PROBE" in prompt:
            system = json.dumps(body["messages"][:-1])
            return self.respond(body, "LOADED_M4" if "source-resume" in system else "MISSING_M4")
        nonce = re.search(r'"nonce": "([a-f0-9]+)"', prompt)[1]
        value = '<button type="button">Save</button>' if '"role": "implementer"' in prompt else "PASS"
        if '"protocol": "implementation-source-v2"' in prompt and '"role": "implementer"' in prompt:
            value = {"src/orders/query.ts": "import {get} from './client'\nexport const list = () => get('/orders')\n",
                     "src/orders/empty.js": "export const empty = 'No orders'\n"}
        if '"protocol": "orders-lab-v2"' in prompt and '"role": "implementer"' in prompt:
            from implementation_orders import SAMPLE
            key = re.search(r'"taskId": "(T[1-4])"', prompt)[1]
            value = json.dumps(SAMPLE[key])
        content = json.dumps(dict(nonce=nonce, value=value, reason="offline test", status="DONE"))
        self.respond(body, content)

    def respond(self, body, content):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for delta, finish in [({"role": "assistant", "content": content}, None), ({}, "stop")]:
            chunk = dict(id="chatcmpl-test", object="chat.completion.chunk", model=body["model"],
                         choices=[dict(index=0, delta=delta, finish_reason=finish)],
                         usage=dict(prompt_tokens=100, completion_tokens=50, total_tokens=150))
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def make_writable(func, path, exc):
    Path(path).chmod(stat.S_IWRITE | stat.S_IREAD)
    func(path)


class WorkerLab(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "one", "two")
        set_efforts(self.config, one=["low"], two=["high", "max"])
        env = patch.dict(os.environ, {"COPILOT_GITHUB_TOKEN": "fake-catalog-token", "REVIEW_BYOK": "0"})
        env.start()
        self.addCleanup(env.stop)
        self.command = [sys.executable, str(Path(__file__).with_name("fake_copilot.py").resolve())]
        self.models = dict(implementer="local/one", verifier="local/two", reviewer="local/two")

    def exercise(self, workers):
        root = lab.create(adapter.DIGEST, adapter.REPORT, 1, copilot=True)
        self.addCleanup(shutil.rmtree, root, onerror=make_writable)
        with self.assertRaisesRegex(ValueError, "worker mismatch"):
            lab.drive(root, adapter.DIGEST, adapter.REPORT)
        workers.run(lab, root)
        return lab.status(root)

    def test_complete(self):
        workers = adapter.Workers(self.command, self.models)
        self.assertEqual(workers.runtime["models"], ["local/one", "local/two"])
        result = self.exercise(workers)
        self.assertEqual(result["status"], "completed", result["queue"])
        self.assertEqual(len(workers.sessions), 3)
        self.assertEqual(result["integrationHead"], result["queue"][0]["candidate"])
        self.assertNotIn("fake-catalog-token", json.dumps(result))

    def test_byok_only_and_per_role_effort(self):
        workers = adapter.Workers(self.command, self.models, efforts=dict(implementer="low", verifier="high", reviewer="max"))
        self.assertEqual("byok", workers.runtime["provider"])
        self.assertEqual(["high", "max"], workers.runtime["efforts"]["local/two"])
        for role, level in workers.efforts.items():
            value, proof = workers.ask(role, {})
            self.assertEqual(level, json.loads(proof)["effort"])
        with self.assertRaisesRegex(ValueError, "effort"):
            adapter.Workers(self.command, self.models, efforts=dict(implementer="max"))
        self.config.unlink()
        with self.assertRaisesRegex(ValueError, "BYOK"):
            adapter.Workers(self.command, self.models)

    def test_three_role_picker(self):
        runtime = adapter.probe(self.command, True)
        stream = io.StringIO("1 2 2\nlow\nhigh\nmax\n")
        with patch("sys.stdin", stream), patch.object(stream, "isatty", return_value=True), patch("sys.stderr", io.StringIO()):
            self.assertEqual(dict(models=self.models, efforts=dict(implementer="low", verifier="high", reviewer="max")),
                             adapter.pick(runtime))

    def test_rejection(self):
        workers = adapter.Workers(self.command + ["--fake-mode", "reject-reviewer"], self.models)
        result = self.exercise(workers)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["integrationHead"], result["settings"]["initial"])
        self.assertIn("reviewer rejected", result["queue"][0]["evidence"])

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            adapter.Workers(self.command, dict(self.models, reviewer="blocked"))
        for mode in ("switched", "ambiguous", "tool", "missing-usage", "reject-implementer", "auth",
                     "stale", "concerns", "unsafe", "hang"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                adapter.Workers(self.command + ["--fake-mode", mode], self.models,
                                timeout=1 if mode == "hang" else 120).ask("implementer", {})

    @unittest.skipUnless(os.getenv("M4_TEST_CLI"), "optional standalone CLI")
    def test_real_binary(self):
        self.run_binary(False)

    @unittest.skipUnless(os.getenv("M4_TEST_CLI"), "optional project agent discovery")
    def test_coordinator(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), LocalModel) as server, tempfile.TemporaryDirectory() as tmp:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                root = Path(tmp).resolve()
                repo = root / "repo"
                agents = repo / ".github/agents"
                agents.mkdir(parents=True)
                lab.git(repo, "init", "--template=", "-b", "main")
                name = "frontend-implementation-v2"
                src = Path(__file__).resolve().parents[1] / ".github/agents" / (name + ".agent.md")
                shutil.copyfile(src, agents / src.name)
                from copilot.provider import _base_environment
                env = _base_environment(root, [])
                config = root / "providers.json"
                config.write_text(json.dumps(dict(
                    providers=[dict(name="local", type="openai", baseUrl=f"http://127.0.0.1:{server.server_port}/v1")],
                    models=[dict(provider="local", id="fixture", maxPromptTokens=64000, maxOutputTokens=4096)])))
                env.update(COPILOT_OFFLINE="true", COPILOT_PROVIDERS_CONFIG=str(config), NO_PROXY="127.0.0.1")
                result = subprocess.run([os.environ["M4_TEST_CLI"], "--model=local/fixture", "--agent=" + name,
                                         "--disable-builtin-mcps", "--no-ask-user", "--sync-session=off",
                                         "--output-format=json", "-p", "M4_COORDINATOR_PROBE"],
                                        cwd=repo, env=env, capture_output=True, timeout=180)
                self.assertEqual(result.returncode, 0, result.stderr[:300])
                self.assertIn(b"LOADED_M4", result.stdout)
            finally:
                server.shutdown()

    @unittest.skipUnless(os.getenv("M4_TEST_ORDERS_CLI"), "optional multi-task CLI")
    def test_real_orders(self):
        self.run_binary(True)

    def run_binary(self, orders):
        with ThreadingHTTPServer(("127.0.0.1", 0), LocalModel) as server, tempfile.TemporaryDirectory() as tmp:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            home = Path(tmp).resolve()
            config = home / ".copilot/providers.json"
            config.parent.mkdir()
            config.write_text(json.dumps(dict(
                providers=[dict(name="local", type="openai", baseUrl=f"http://127.0.0.1:{server.server_port}/v1")],
                models=[dict(provider="local", id="fixture", maxPromptTokens=64000, maxOutputTokens=4096)])))
            config.chmod(0o600)
            with ExitStack() as stack, patch.object(Path, "home", return_value=home), patch.dict(
                    os.environ, COPILOT_PROVIDERS_CONFIG=str(config), NO_PROXY="127.0.0.1"):
                stack.callback(server.shutdown)
                binary = os.environ["M4_TEST_ORDERS_CLI" if orders else "M4_TEST_CLI"]
                workers = adapter.Workers(adapter.executable(binary),
                                          dict.fromkeys(adapter.ROLES, "local/fixture"))
                if orders:
                    from implementation_orders import Orders
                    from implementation import preview
                    project = Orders(workers, preview, 0)
                    root = lab.create(None, None, 2, project=project)
                    self.addCleanup(shutil.rmtree, root, onerror=make_writable)
                    workers.run(lab, root, project)
                    result = lab.status(root)
                    self.assertEqual(result["status"], "completed", result["queue"])
                    self.assertEqual(len(workers.sessions), 13)
                    return
                result = self.exercise(workers)
                self.assertEqual(result["status"], "completed", result["queue"])
                self.assertEqual(len(workers.sessions), 3)
