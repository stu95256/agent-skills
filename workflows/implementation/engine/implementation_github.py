"""GitHub-hosted model support for implementation workers only."""
import os
import re
import subprocess
import tempfile
import time

from review_copilot import _base_environment, _process_options, _stop
from review_evidence import canonical_json
from review_preflight import load_object

TOKEN_NAMES = ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


def environment(root, job, secrets):
    env = _base_environment(root, secrets)
    for name in TOKEN_NAMES:
        if os.getenv(name):
            env[name] = os.environ[name]
            secrets.append(env[name])
            break
    return env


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
    env = environment(root, {}, [])
    token = next((key for key in TOKEN_NAMES if key in env), None)
    if not token:
        raise ValueError("Missing implementation worker token")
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
            raise ValueError("Copilot models.list failed. Check worker authentication and CLI support") from None
        finally:
            try:
                process.stdin.close()
                process.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                _stop(process)
    return [row.get("id") for row in rows if isinstance(row, dict) and not row.get("utility")
            and ("policy" not in row or row["policy"] is None or
                 isinstance(row["policy"], dict) and row["policy"].get("state") == "enabled")]
