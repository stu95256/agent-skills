"""Validate CLI session events and account for reported usage."""
import math
from pathlib import Path
import re

from .codec import canonical_json, digest, load_object


OVERFLOW = re.compile(r"(?i)context_length_exceeded|context (?:window|length) exceeded|maximum context length|"
                      r"prompt (?:is )?too long|too many input tokens|input exceeds.*token limit")


METRICS = {"input_tokens": "inputTokens", "output_tokens": "outputTokens",
           "cached_tokens": "cacheReadTokens", "nano_aiu": "totalNanoAiu", "ai_credits": "aiCredits"}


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


def snapshot_calls(events):
    """Bind each approved MCP request to its actual returned content, including parallel calls."""
    requests, started, results = {}, set(), {}
    for event in events:
        data, kind = event.get("data", {}), event["type"]
        for request in data.get("toolRequests") or []:
            if (kind != "assistant.message" or not isinstance(request, dict)
                    or request.get("mcpServerName") != "snapshot" or not isinstance(request.get("toolCallId"), str)
                    or not request["toolCallId"] or not isinstance(request.get("arguments"), dict)
                    or request["toolCallId"] in requests):
                raise ValueError("foreign or duplicate tool request")
            name = request.get("mcpToolName")
            if name not in ("list", "search", "read", "package") or request.get("name") != "snapshot-" + name:
                raise ValueError("unapproved snapshot tool")
            requests[request["toolCallId"]] = dict(tool=name, arguments=request.get("arguments"))
        if not kind.startswith("tool."):
            continue
        key = data.get("toolCallId")
        if not isinstance(key, str) or key not in requests or key in results:
            raise ValueError("unmatched tool event")
        call = requests[key]
        if kind == "tool.execution_start":
            if (key in started or data.get("mcpServerName") != "snapshot"
                    or data.get("toolName") != "snapshot-" + call["tool"]
                    or data.get("arguments") != call["arguments"]):
                raise ValueError("snapshot call differs from request")
            started.add(key)
        elif kind == "tool.execution_complete" and key in started and data.get("success") is True:
            result = data.get("result")
            if not isinstance(result, dict) or not isinstance(result.get("content"), str):
                raise ValueError("missing snapshot tool result")
            body = load_object(result["content"])
            if "error" not in body:
                record = body.get("evidence")
                if (not isinstance(record, dict) or any(record.get(k) != v for k, v in call.items())
                        or body.get("evidence_id") != "sha256:" + digest(canonical_json(record))):
                    raise ValueError("snapshot result does not match request")
                call["evidence_id"] = body["evidence_id"]
            results[key] = call
        else:
            raise ValueError("unexpected tool execution")
    if results.keys() != requests.keys():
        raise ValueError("unfinished snapshot call")
    return list(results.values())


def _parse(attempt: dict, home: Path, requested: str, *, snapshot=False) -> None:
    events = _events(attempt["stdout"])
    errors = [e.get("data", {}) for e in events if e["type"] == "session.error"]
    if errors:
        _usage(attempt, events)
        code = _count(errors[-1].get("statusCode"))
        if OVERFLOW.search(str(errors[-1].get("message", ""))) or errors[-1].get("code") == "context_length_exceeded":
            attempt.update(contextOverflow=True, retryable=False)
        elif code in (429, 502, 503, 504) and not _messages(events):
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
        if ((not snapshot and (kind.startswith("tool.") or data.get("toolRequests")))
                or kind.startswith("subagent.started") or event.get("agentId")
                or data.get("parentToolCallId") or kind == "permission.requested"):
            raise ValueError("worker attempted tool use or delegation")
        if kind == "assistant.usage" and (data.get("contentFilterTriggered")
                                          or data.get("finishReason") not in ((None, "stop", "tool_calls") if snapshot else (None, "stop"))):
            raise ValueError("incomplete Copilot response")
    if snapshot:
        live_calls, saved_calls = snapshot_calls(events), snapshot_calls(saved)
        if saved_calls and live_calls and saved_calls != live_calls:
            raise ValueError("snapshot history differs from streamed calls")
        attempt["snapshotCalls"] = live_calls or saved_calls
        events, saved = ([e for e in stream if not e.get("data", {}).get("toolRequests")] for stream in (events, saved))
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
