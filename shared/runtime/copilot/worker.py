"""Mount a private role and supervise one isolated CLI invocation."""
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

from .codec import canonical_json
from .provider import _environment
from .usage import OVERFLOW, _parse


# Keep the existing qualified agent IDs for recorded jobs and CLI compatibility.
WORKER_NAME = "review-worker"
FLAGS = (
    "--sync-session=off", "--output-format=json", "--no-ask-user", "--no-custom-instructions",
    "--available-tools=view", "--deny-tool=read,write,shell,url,memory",
    "--disable-builtin-mcps", "--disable-mcp-server=computer-use",
)
REQUIRED_FLAGS = ("--agent", "--model", "--plugin-dir", *(arg.split("=")[0] for arg in FLAGS))


def qualified_agent(agent_id):
    return f"{WORKER_NAME}:{agent_id}"


def mount_worker(root, role, name, *, snapshot=False):
    """A private agent-only plugin avoids loading other agents, skills or hooks."""
    agent_id, content = role
    plugin = root / (agent_id + ("-snapshot" if snapshot else ""))
    if not plugin.exists():
        directory = plugin / "com.github.copilot/agents"
        directory.mkdir(parents=True)
        (plugin / "plugin.json").write_bytes(canonical_json({
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            "name": WORKER_NAME, "version": "1.0.0", "description": name}))
        body = content.split("\n---\n", 1)[1]
        tools = "[snapshot/*]" if snapshot else "[]"
        worker = f"---\nname: {name}\ndescription: {name}\ntools: {tools}\n---\n" + body
        (directory / (agent_id + ".agent.md")).write_bytes(worker.encode())
    return plugin


def _stop(process: subprocess.Popen) -> bool:
    """Confirm termination of the process group. Otherwise keep the journal locked."""
    try:
        if os.name == "nt":
            taskkill = Path(os.environ["SYSTEMROOT"]) / "System32/taskkill.exe"
            killed = subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                                    capture_output=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            process.wait(timeout=2)
            return killed.returncode == 0
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=2)
        for _ in range(20):
            try:
                os.killpg(process.pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(.05)
    except (OSError, subprocess.TimeoutExpired):
        try:
            process.kill()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return False


def _process_options():
    return ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
            if os.name == "nt" else {"start_new_session": True})


def _invoke(job, attempt, command, plugin_dir, root, timeout, cancel, launch):
    env = _environment(root, job)
    cwd = root / "work"
    cwd.mkdir()
    agent_id = job["agentId"]
    if job.get("agentSha256") and ":" not in agent_id:
        # CLI 1.0.129 resolves agents in the isolated plugin by qualified ID.
        agent_id = qualified_agent(agent_id)
    argv = [*command, *FLAGS, "--agent=" + agent_id, "--model=" + job["model"],
            "--plugin-dir=" + str(job.get("pluginDir", plugin_dir))]
    # Only the dispatcher can provide this in-process factory. Never execute plan-supplied commands.
    snapshot = job.get("_snapshot")
    if callable(snapshot):
        server = snapshot(root)
        argv.remove("--available-tools=view")
        argv.extend(["--available-tools=" + ",".join("snapshot-" + t for t in server["tools"]),
                     "--allow-tool=snapshot",
                     "--additional-mcp-config=" + canonical_json({"mcpServers": {"snapshot": server}}).decode().strip()])
    if job.get("effort", "default") != "default":
        argv.append("--reasoning-effort=" + job["effort"])
    # Regular file descriptors avoid a blocked stdin write on Windows when a
    # worker doesn't read a large prompt. Preserve partial output on timeout.
    with tempfile.TemporaryFile(dir=root) as stdin, tempfile.TemporaryFile(dir=root) as stdout, \
            tempfile.TemporaryFile(dir=root) as stderr:
        stdin.write(job["prompt"].encode("utf-8"))
        stdin.seek(0)
        process = launch(lambda: subprocess.Popen(argv, cwd=cwd, env=env, stdin=stdin,
                                                   stdout=stdout, stderr=stderr, **_process_options()))
        if process is None:
            attempt.update(status="cancelled", error="cancelled before launch")
            return
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or cancel.is_set():
                    reason = "cancelled" if cancel.is_set() else "timeout"
                    if not _stop(process):
                        reason = "unknown"
                        cancel.set()
                    attempt.update(status=reason, error=f"worker {reason}")
                    break
                try:
                    process.wait(timeout=min(.05, remaining))
                except subprocess.TimeoutExpired:
                    pass
        except BaseException:
            if not _stop(process):
                attempt["status"] = "unknown"
                cancel.set()
            raise
        stdout.seek(0)
        stderr.seek(0)
        attempt.update(exitCode=process.returncode, stdout=stdout.read(), stderr=stderr.read())
    if attempt["status"] in ("timeout", "cancelled", "unknown"):
        return
    try:
        _parse(attempt, Path(env["COPILOT_HOME"]), job["model"], snapshot=callable(snapshot))
        if process.returncode == 0:
            attempt["status"] = "returned"
            return
    except (ValueError, RecursionError, OverflowError) as exc:
        attempt["error"] = f"invalid Copilot output: {exc}"
    if process.returncode and "raw" not in attempt:
        diagnostic = attempt["stderr"].decode("utf-8", "replace")
        if attempt.get("contextOverflow") or OVERFLOW.search(diagnostic):
            attempt.update(contextOverflow=True, retryable=False, error="Copilot context overflow")
        elif re.search(r"(?i)rate[ _-]?limit|too many requests|\b429\b", diagnostic):
            attempt.update(rateLimited=True, retryable=True, error="Copilot rate limit")
        elif re.search(r"(?i)\b(502|503|504|ECONNRESET|ETIMEDOUT|EAI_AGAIN)\b", diagnostic):
            attempt.update(retryable=True, error="transient Copilot error")
        else:
            attempt["error"] = f"Copilot exited {process.returncode}. Check stderr and model access"
    elif process.returncode:
        attempt["error"] = f"Copilot exited {process.returncode} despite a complete result"
