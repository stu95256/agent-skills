"""Read Copilot's model picker through an isolated, prompt-free ACP session."""
from __future__ import annotations

import re
import subprocess
import threading

from . import worker
from .codec import canonical_json, load_object
from .provider import _base_environment


class Catalog(dict):
    """Keep the public model -> effort mapping compatible with existing pickers."""
    def __init__(self):
        super().__init__()
        self.limits = {}


def _request(process, number, method, *, updates=None, **params):
    message = dict(jsonrpc="2.0", id=number, method=method, params=params)
    process.stdin.write(canonical_json(message))
    process.stdin.flush()
    for _ in range(128):
        line = process.stdout.readline(2**21)
        if not line.endswith(b"\n"):
            raise ValueError
        response = load_object(line.decode("utf-8"))
        if response.get("jsonrpc") != "2.0":
            raise ValueError
        if "method" in response and "id" not in response:
            if updates is not None and response["method"] == "session/update":
                event = response.get("params", {})
                if isinstance(event, dict) and event.get("sessionId") == params.get("sessionId"):
                    update = event.get("update")
                    if isinstance(update, dict) and update.get("sessionUpdate") == "usage_update":
                        if update.get("modelId") == params.get("value"):
                            updates.append(update.get("size"))
            continue  # Notifications only. Never service a tool or permission request.
        if response.get("id") != number or "method" in response or "error" in response:
            raise ValueError
        return response["result"]
    raise ValueError


def _options(result):
    options = {}
    for option in result["configOptions"]:
        key = option["id"]
        if key in ("model", "reasoning_effort"):
            if key in options or option["type"] != "select":
                raise ValueError
            options[key] = option
    return options


def _rows(option):
    for row in option["options"]:
        if "options" in row:
            yield from _rows(row)
        elif (row.get("_meta") or {}).get("copilotEnablement") not in ("disabled", "blocked"):
            yield row


def _values(option):
    for row in _rows(option):
        yield row["value"]


def _discover(process, root, valid_model):
    result = _request(process, 1, "initialize", protocolVersion=1, clientCapabilities={})
    if result["protocolVersion"] != 1:
        raise ValueError
    session = _request(process, 2, "session/new", cwd=str(root), mcpServers=[])
    options = _options(session)
    models = dict.fromkeys(mid for mid in _values(options["model"])
                           if isinstance(mid, str) and valid_model(mid))
    catalog = Catalog()
    for number, mid in enumerate(models, 3):
        updates = []
        if options["model"]["currentValue"] != mid:
            result = _request(process, number, "session/set_config_option",
                              updates=updates, sessionId=session["sessionId"], configId="model", value=mid)
            options = _options(result)
            if options["model"]["currentValue"] != mid:
                raise ValueError
        for row in _rows(options["model"]):
            if row.get("value") == mid:
                meta = row.get("_meta") or {}
                limits = meta.get("limits", meta)
                if isinstance(limits, dict):
                    catalog.limits[mid] = {k: limits[k] for k in ("max_context_window_tokens", "max_prompt_tokens")
                                           if type(limits.get(k)) is int and limits[k] > 0}
        if updates and type(updates[-1]) is int and updates[-1] > 0:
            catalog.limits.setdefault(mid, {})["max_context_window_tokens"] = updates[-1]
        # Reasoning options belong to the active model only.
        levels = _values(options["reasoning_effort"]) if "reasoning_effort" in options else ()
        catalog[mid] = list(dict.fromkeys(level for level in levels if isinstance(level, str)
                                          and re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", level)
                                          and level != "default"))
    return catalog


def discover(command, root, config, valid_model, timeout=60):
    env = _base_environment(root)
    env.update(COPILOT_OFFLINE="true", COPILOT_PROVIDERS_CONFIG=str(config))
    argv = [*command, "--acp", "--stdio", "--no-auto-update", "--no-auto-login",
            "--no-custom-instructions", "--disable-builtin-mcps", "--disable-mcp-server=computer-use",
            "--sync-session=off"]
    with subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, **worker._process_options()) as process:
        timer = threading.Timer(timeout, worker._stop, args=(process,))
        timer.start()
        try:
            return _discover(process, root, valid_model)
        except (OSError, TypeError, KeyError, ValueError, AttributeError, RecursionError):
            # Never include raw ACP diagnostics or provider metadata in workflow output.
            raise ValueError("Copilot ACP model discovery failed. Check CLI support and BYOK settings") from None
        finally:
            timer.cancel()
            timer.join()
            if process.poll() is None:
                try:
                    process.stdin.close()
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    worker._stop(process)
