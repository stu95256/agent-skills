"""Copilot process transport for review_dispatch. Never decides review acceptance."""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
import heapq
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

from review_evidence import canonical_json, digest
from review_preflight import load_object


RETRY_DELAY = 3
RATE_DELAY = 60
FLAGS = (
    "--sync-session=off", "--output-format=json", "--no-ask-user", "--no-custom-instructions",
    "--available-tools=view", "--deny-tool=read,write,shell,url,memory",
    "--disable-builtin-mcps", "--disable-mcp-server=computer-use",
)
REQUIRED_FLAGS = ("--agent", "--model", "--plugin-dir", *(arg.split("=")[0] for arg in FLAGS))
TOKEN_NAMES = ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")
METRICS = {"input_tokens": "inputTokens", "output_tokens": "outputTokens",
           "cached_tokens": "cacheReadTokens", "nano_aiu": "totalNanoAiu", "ai_credits": "aiCredits"}


def _provider_config(boundaries=()):
    path = Path(os.getenv("COPILOT_PROVIDERS_CONFIG", ""))
    home = Path.home().resolve()
    if (os.getenv("REVIEW_BYOK") != "1" or not path.is_absolute()
            or not any(path.is_relative_to(base) for base in (home / ".copilot", home / ".config/agent-skills"))
            or path.resolve(strict=True) != path or not path.is_file()
            or any(path.is_relative_to(directory) for directory in boundaries)):
        raise ValueError("BYOK needs REVIEW_BYOK=1 and a trusted absolute COPILOT_PROVIDERS_CONFIG")
    info = path.stat()
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError("BYOK configuration must be private to this account (chmod 600)")
    try:
        return load_object(path.read_text(encoding="utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("invalid static BYOK configuration") from None


def _provider(model: str, boundaries=(), *, config=None) -> dict | None:
    """Select one static, explicitly enabled BYOK provider. No helper commands."""
    if "/" not in model:
        return None
    if config is None:
        config = _provider_config(boundaries)
    name, _, model_id = model.partition("/")
    try:
        provider, = [p for p in config["providers"] if p["name"] == name]
        selected, = [m for m in config["models"] if m["provider"] == name and m["id"] == model_id]
        url = urlsplit(provider["baseUrl"])
        azure = provider.get("azure", {})
        if (not name or not model_id or not url.hostname or url.username is not None or url.query or url.fragment
                or not (url.scheme == "https" or (url.scheme == "http" and url.hostname in ("127.0.0.1", "::1", "localhost")))
                or provider.keys() - {"name", "type", "baseUrl", "apiKey", "bearerToken", "wireApi", "azure"}
                or any(not isinstance(v, str) for k, v in provider.items() if k != "azure")
                or not isinstance(azure, dict) or azure.keys() - {"apiVersion"}
                or not isinstance(azure.get("apiVersion", ""), str)
                or selected.keys() - {"id", "provider", "wireModel", "modelId", "maxPromptTokens", "maxOutputTokens"}
                or any(type(v) not in (str, int) for v in selected.values())):
            raise ValueError
        return {"providers": [provider], "models": [selected]}
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        raise ValueError("invalid or unsupported static BYOK provider/model configuration") from None


def provider_identity(model: str, boundaries=()) -> str | None:
    provider = _provider(model, boundaries)
    return digest(canonical_json(provider)) if provider else None


def byok_models():
    config = _provider_config()
    rows = config.get("models")
    if not isinstance(rows, list):
        raise ValueError("missing static BYOK models")
    for row in rows:
        if isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ("provider", "id")):
            model = row["provider"] + "/" + row["id"]
            try:
                _provider(model, config=config)
            except ValueError:
                continue
            yield model


def _environment(root: Path, job: dict, secrets: list[str]) -> dict:
    # Do not inherit the coordinator's session, custom skills, prompts, Git
    # overrides, provider, startup scripts or unrelated credentials.
    keep = ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "LANG", "LC_ALL",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "HTTPS_PROXY", "NO_PROXY")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    home = root / "home"
    home.mkdir()
    env.update(HOME=str(home), USERPROFILE=str(home), COPILOT_HOME=str(home / ".copilot"),
               TMPDIR=str(root), TEMP=str(root), TMP=str(root), COPILOT_AUTO_UPDATE="false")
    provider = _provider(job["model"])
    if provider:
        data = canonical_json(provider)
        if "providerSha256" in job and digest(data) != job["providerSha256"]:
            raise ValueError("BYOK provider changed after preflight")
        private = home / "providers.json"
        with private.open("xb") as stream:
            private.chmod(0o600)
            stream.write(data)
        # Suppress GitHub login and telemetry. The selected provider can still
        # be a remote endpoint and receives the supplied prompt.
        env.update(COPILOT_PROVIDERS_CONFIG=str(private), COPILOT_OFFLINE="true")
        secrets.extend(provider["providers"][0].get(key, "") for key in ("apiKey", "bearerToken"))
    else:
        for name in TOKEN_NAMES:
            if os.getenv(name):
                env[name] = os.environ[name]
                secrets.append(env[name])
                break
    if "HTTPS_PROXY" in env and "@" in env["HTTPS_PROXY"]:
        secrets.extend((env["HTTPS_PROXY"], urlsplit(env["HTTPS_PROXY"]).password or ""))
    return env


def _events(data: bytes) -> list[dict]:
    # A Unicode line separator is legal inside a JSON string. Split only on LF.
    rows = [load_object(line.decode("utf-8")) for line in data.split(b"\n") if line.strip()]
    for event in rows:
        if not isinstance(event.get("type"), str) or not event["type"] or not isinstance(event.get("data", {}), dict):
            raise ValueError("invalid Copilot event")
    for kind in ("session.start", "session.shutdown"):
        if sum(event["type"] == kind for event in rows) > 1:
            raise ValueError("multiple Copilot sessions")
    return rows


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _usage(attempt: dict, events: list[dict]) -> None:
    """Use one accounting source. Never sum checkpoints or convert multiplier cost to credits."""
    metrics = attempt["usage"]
    shutdown = [e["data"] for e in events if e["type"] == "session.shutdown" and e.get("data")]
    usage = [e["data"] for e in events if e["type"] == "assistant.usage" and e.get("data")]
    messages = [e["data"] for e in events if e["type"] == "assistant.message" and e.get("data")]
    models = {u.get("model") for u in usage if isinstance(u.get("model"), str)}
    if shutdown:
        by_model = shutdown[-1].get("modelMetrics", {})
        if isinstance(by_model, dict) and by_model:
            models.update(by_model)
            usage = [v.get("usage", {}) if isinstance(v, dict) else {} for v in by_model.values()]
    if len(models) == 1:
        attempt["actualModel"] = next(iter(models))
    for key in ("input_tokens", "output_tokens", "cached_tokens"):
        values = [_count(u.get(METRICS[key])) if isinstance(u, dict) else None for u in usage]
        if values and None not in values:
            metrics[key] = sum(values)
    if metrics["output_tokens"] is None and len(messages) == 1 and len(usage) <= 1:
        metrics["output_tokens"] = _count(messages[0].get("outputTokens"))
    for event in events:
        if event["type"] in ("session.usage_checkpoint", "session.shutdown"):
            totals = event.get("data", {})
        elif event["type"] == "result" and isinstance(event.get("usage"), dict):
            totals = event["usage"]
        else:
            continue
        if _count(totals.get("totalNanoAiu")) is not None:
            metrics["nano_aiu"] = totals["totalNanoAiu"]
        credits = totals.get("aiCredits")
        if type(credits) in (int, float) and math.isfinite(credits) and credits >= 0:
            metrics["ai_credits"] = credits
    if len(models) > 1:
        raise ValueError("multiple worker models observed")


def _saved_events(home: Path, session: str, attempt: dict) -> list[dict]:
    # CLI stdout may omit SDK events. Only consult this fresh home and the
    # session named by the terminal result, never a shared or most-recent log.
    path = home / "session-state" / session / "events.jsonl"
    if not path.is_file():
        return []
    if path.resolve() != path:
        raise ValueError("unexpected session path")
    attempt["sessionEvents"] = path.read_bytes()
    return _events(attempt["sessionEvents"])


def _messages(rows: list[dict]) -> list:
    return [e.get("data", {}).get("content") for e in rows if e["type"] == "assistant.message"
            and e.get("data", {}).get("phase") in (None, "response", "final_answer")]


def _parse(attempt: dict, home: Path, requested: str) -> None:
    events = _events(attempt["stdout"])
    errors = [e.get("data", {}) for e in events if e["type"] == "session.error"]
    if errors:
        _usage(attempt, events)
        code = _count(errors[-1].get("statusCode"))
        if code in (429, 502, 503, 504) and not _messages(events):
            attempt.update(rateLimited=code == 429, retryable=True)
        raise ValueError(f"Copilot session.error (status {code})")
    if not events or events[-1]["type"] != "result" or any(e["type"] == "result" for e in events[:-1]):
        raise ValueError("missing or ambiguous Copilot JSONL result")
    result = events[-1]
    session = result.get("sessionId")
    if not isinstance(session, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", session):
        raise ValueError("invalid Copilot session ID")
    attempt["sessionId"] = session
    saved = _saved_events(home, session, attempt)
    all_events = events + saved
    # CLI 1.0.129 can report the bare BYOK model in usage. Only accept
    # that spelling when session.start binds it to the requested provider.
    selected = [e["data"].get("selectedModel") for e in all_events
                if e["type"] == "session.start" and e.get("data", {}).get("selectedModel")]
    if any(model != requested for model in selected):
        raise ValueError("session selected a different model")
    accepted = {requested}
    if selected and "/" in requested:
        accepted.add(requested.split("/", 1)[1])
    # Never sum two copies of streamed usage. Check model observations in both.
    streamed = {event["type"] for event in events}
    supplement = [event for event in saved if event["type"] not in streamed]
    _usage(attempt, events + supplement)
    for event in all_events:
        data = event.get("data", {})
        if event["type"] == "assistant.usage" and data.get("model") is not None and data["model"] not in accepted:
            raise ValueError("observed worker model differs from requested model")
        if event["type"] == "session.shutdown" and any(
                name not in accepted for name in (data.get("modelMetrics") or {})):
            raise ValueError("session models differ from requested model")
    if _count(result.get("exitCode")) != 0:
        raise ValueError("Copilot result reports failure")
    if attempt["actualModel"] in accepted:
        attempt["actualModel"] = requested
    elif attempt["actualModel"] is not None:
        raise ValueError("observed worker model differs from requested model")
    for event in all_events:
        kind, data = event["type"], event.get("data", {})
        if kind == "session.start" and data.get("sessionId") != session:
            raise ValueError("Copilot session mismatch")
        if kind in ("session.error", "session.resume", "abort", "error") or data.get("aborted"):
            raise ValueError("Copilot session aborted or errored")
        if (kind.startswith(("tool.", "subagent.started")) or event.get("agentId") or data.get("toolRequests")
                or data.get("parentToolCallId") or kind == "permission.requested"):
            raise ValueError("worker attempted tool use or delegation")
        if kind == "assistant.usage" and (data.get("contentFilterTriggered")
                                          or data.get("finishReason") not in (None, "stop")):
            raise ValueError("incomplete Copilot response")
    live, recorded = _messages(events), _messages(saved)
    if live and recorded and live != recorded:
        raise ValueError("conflicting streamed and recorded responses")
    if not live and recorded:
        if not {"session.start", "session.shutdown"} <= {e["type"] for e in saved}:
            raise ValueError("incomplete saved session")
        chunks = [e.get("data", {}).get("deltaContent") for e in events if e["type"] == "assistant.message_delta"]
        if not chunks or not all(isinstance(c, str) for c in chunks) or recorded != ["".join(chunks)]:
            raise ValueError("saved response differs from streamed deltas")
    replies = live or recorded
    if len(replies) != 1 or not isinstance(replies[0], str) or not replies[0].strip():
        raise ValueError("expected one complete nonempty assistant.message")
    replies[0].encode("utf-8")
    attempt["raw"] = replies[0]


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


def _catalog_request(stream, process, deadline, request_id, method):
    body = canonical_json(dict(jsonrpc="2.0", id=request_id, method=method, params={}))
    process.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    process.stdin.flush()

    # Read a regular file with an independent offset. Never wait for pipe EOF
    # from a descendant that inherited stdout after the CLI exited.
    def read_exact(count):
        data = bytearray()
        while len(data) < count:
            if time.monotonic() >= deadline:
                raise TimeoutError
            finished = process.poll() is not None
            chunk = stream.read(count - len(data))
            if chunk:
                data.extend(chunk)
            elif finished:
                raise ValueError("CLI exited before returning model IDs")
            else:
                time.sleep(.025)
        return data

    # SDK stdio uses Content-Length framing. Ignore notifications, never service tool requests.
    for _ in range(32):
        line = bytearray()
        while not line.endswith(b"\r\n\r\n") and len(line) < 128:
            line.extend(read_exact(1))
        header = re.fullmatch(rb"Content-Length: ([0-9]{1,8})\r\n\r\n", line, re.I)
        if not header:
            break
        length = int(header[1])
        if not 0 < length <= 4 * 1024 * 1024:
            break
        data = read_exact(length)
        event = load_object(data.decode("utf-8"))
        if event.get("jsonrpc") != "2.0":
            break
        if "method" in event and "id" not in event:
            continue
        if event.get("id") != request_id or "method" in event or "error" in event:
            break
        return event["result"]
    raise ValueError("invalid catalog response")


def github_models(command, root, timeout=15):
    """One sessionless catalog request with the same isolated credentials as workers."""
    env = _environment(root, {"model": ""}, [])
    token = next((key for key in TOKEN_NAMES if key in env), None)
    if not token:
        raise ValueError("isolated workers need COPILOT_GITHUB_TOKEN, GH_TOKEN or GITHUB_TOKEN")
    argv = [*command, "--headless", "--stdio", "--no-auto-update", "--no-auto-login", "--auth-token-env", token]
    with tempfile.NamedTemporaryFile() as output, \
            open(output.name, "rb", opener=lambda p, f: os.open(p, f | getattr(os, "O_TEMPORARY", 0))) as reader, \
            subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.PIPE, stdout=output,
                             stderr=subprocess.DEVNULL, **_process_options()) as process:
        try:
            deadline = time.monotonic() + timeout
            hello = _catalog_request(reader, process, deadline, 1, "connect")
            if hello["ok"] is not True or type(hello["protocolVersion"]) is not int:
                raise ValueError("invalid CLI handshake")
            rows = _catalog_request(reader, process, deadline, 2, "models.list")["models"]
            if not isinstance(rows, list):
                raise ValueError("invalid catalog")
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            raise ValueError("Copilot models.list failed. Check worker authentication and CLI support, "
                             "or confirm IDs with /model and set both REVIEW_MODEL and REVIEW_VALIDATOR_MODEL") from None
        finally:
            try:
                process.stdin.close()
                process.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                _stop(process)
    return [row.get("id") for row in rows if isinstance(row, dict) and not row.get("utility")
            and ("policy" not in row or row["policy"] is None or
                 isinstance(row["policy"], dict) and row["policy"].get("state") == "enabled")]


def _invoke(job, attempt, command, plugin_dir, root, timeout, cancel, launch, secrets):
    env = _environment(root, job, secrets)
    cwd = root / "work"
    cwd.mkdir()
    agent_id = job["agentId"]
    if job.get("agentSha256") and ":" not in agent_id:
        # CLI 1.0.129 resolves agents in the isolated plugin by qualified ID.
        agent_id = "review-worker:" + agent_id
    argv = [*command, *FLAGS, "--agent=" + agent_id, "--model=" + job["model"],
            "--plugin-dir=" + str(job.get("pluginDir", plugin_dir))]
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
        _parse(attempt, Path(env["COPILOT_HOME"]), job["model"])
        if process.returncode == 0:
            attempt["status"] = "returned"
            return
    except (ValueError, RecursionError, OverflowError) as exc:
        attempt["error"] = f"invalid Copilot output: {exc}"
    if process.returncode and "raw" not in attempt:
        diagnostic = attempt["stderr"].decode("utf-8", "replace")
        if re.search(r"(?i)rate[ _-]?limit|too many requests|\b429\b", diagnostic):
            attempt.update(rateLimited=True, retryable=True, error="Copilot rate limit")
        elif re.search(r"(?i)\b(502|503|504|ECONNRESET|ETIMEDOUT|EAI_AGAIN)\b", diagnostic):
            attempt.update(retryable=True, error="transient Copilot error")
        else:
            attempt["error"] = f"Copilot exited {process.returncode}. Check stderr, login and model access"
    elif process.returncode:
        attempt["error"] = f"Copilot exited {process.returncode} despite a complete result"


def _redact(attempt, secrets):
    for value in secrets:
        if not value:
            continue
        for field in ("stdout", "stderr", "sessionEvents", "raw", "error", "actualModel", "sessionId"):
            if attempt.get(field):
                secret = value.encode() if isinstance(attempt[field], bytes) else value
                if secret in attempt[field]:
                    replacement = b"[redacted]" if isinstance(secret, bytes) else "[redacted]"
                    attempt[field] = attempt[field].replace(secret, replacement)
                    attempt["redacted"] = True
    if attempt.get("redacted") and attempt["status"] == "returned":
        attempt.update(status="error", error="worker output contained a credential")


def run_jobs(jobs: list[dict], *, plugin_dir: Path, command: list[str], work_dir: Path,
             max_concurrency=2, launch_interval=0., timeout=600., max_retries=2,
             cancel: threading.Event | None = None, on_start=None, on_finish=None) -> list[dict]:
    """Run prepared, non-reused jobs. Journal callbacks mutate and persist attempts.

    One future represents one invocation. Delayed retries hold no capacity.
    The caller owns the run lock and maps SIGINT/SIGTERM onto the cancel event.
    """
    if (type(max_concurrency) is not int or max_concurrency < 1 or type(max_retries) is not int
            or max_retries < 0 or not math.isfinite(timeout) or timeout <= 0
            or not math.isfinite(launch_interval) or launch_interval < 0):
        raise ValueError("invalid Copilot scheduling settings")
    cancel = cancel or threading.Event()
    lock = threading.Lock()
    next_launch = 0.
    outcomes = [{"jobId": j["id"], "status": "failed", "attempts": list(j.get("attempts", []))} for j in jobs]

    def launch(start):
        nonlocal next_launch
        with lock:
            while not cancel.is_set():
                delay = next_launch - time.monotonic()
                if delay <= 0:
                    process = start()
                    next_launch = time.monotonic() + launch_interval
                    return process
                cancel.wait(min(delay, 1.))
        return None

    def once(index):
        result, job = outcomes[index], jobs[index]
        number = len(result["attempts"]) + 1
        if cancel.is_set():
            result.update(status="cancelled", error="stage cancelled")
            return
        if on_start:
            on_start(job, number)
        started = time.monotonic()
        attempt = {"number": number, "status": "error", "startedAt": datetime.now(timezone.utc).isoformat(),
                   "stdout": b"", "stderr": b"", "actualModel": None, "exitCode": None,
                   "usage": dict.fromkeys(METRICS), "rateLimited": False, "retryable": False}
        secrets = []
        try:
            with tempfile.TemporaryDirectory(dir=work_dir) as directory:
                _invoke(job, attempt, command, plugin_dir, Path(directory).resolve(), timeout, cancel, launch, secrets)
        except (OSError, ValueError) as exc:
            attempt.update(error=f"worker I/O failure: {exc}", retryable=False)
            if attempt["status"] != "unknown":
                attempt["status"] = "error"
        attempt.update(endedAt=datetime.now(timezone.utc).isoformat(), duration_seconds=time.monotonic() - started)
        _redact(attempt, secrets)
        if on_finish:
            on_finish(job, attempt)
        result["attempts"].append(attempt)
        status = attempt["status"]
        if status in ("returned", "unknown", "cancelled"):
            result["status"] = status
        if status == "returned":
            result.pop("error", None)
        else:
            result["error"] = attempt.get("error", status)

    pending = []

    def enqueue(index):
        result = outcomes[index]
        previous = result["attempts"]
        if any(a.get("status") == "unknown" for a in previous):
            result.update(status="unknown", error="prior attempt did not settle")
            cancel.set()
            return
        if len(previous) > max_retries:
            result.setdefault("error", "attempt budget exhausted")
            return
        when = 0.
        if previous and previous[-1].get("retryable"):
            when = time.monotonic() + (RATE_DELAY if previous[-1].get("rateLimited") else RETRY_DELAY)
        heapq.heappush(pending, (when, index))

    for index in range(len(jobs)):
        enqueue(index)
    active = {}
    with ThreadPoolExecutor(max_workers=max_concurrency) as pool:
        while pending or active:
            if cancel.is_set():
                for _, i in pending:
                    outcomes[i].update(status="cancelled", error="stage cancelled")
                pending.clear()
            while pending and len(active) < max_concurrency and pending[0][0] <= time.monotonic():
                _, i = heapq.heappop(pending)
                active[pool.submit(once, i)] = i
            if not active:
                if pending:
                    cancel.wait(max(0., pending[0][0] - time.monotonic()))
                continue
            delay = max(0., pending[0][0] - time.monotonic()) if pending and len(active) < max_concurrency else None
            done, _ = wait(active, timeout=delay, return_when=FIRST_COMPLETED)
            for future in done:
                i = active.pop(future)
                result = outcomes[i]
                try:
                    future.result()
                except Exception as exc:
                    result.update(status="unknown", error=f"worker or journal failure: {exc}")
                    cancel.set()
                if result["status"] == "failed" and result["attempts"][-1].get("retryable"):
                    enqueue(i)
    return outcomes
