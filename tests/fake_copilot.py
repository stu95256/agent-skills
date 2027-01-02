"""Subprocess fixture. Only tests explicitly run this file as their CLI."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def option(key: str, default: str = "") -> str:
    for index, arg in enumerate(sys.argv):
        if arg == key:
            return sys.argv[index + 1]
        if arg.startswith(key + "="):
            return arg[len(key) + 1:]
    return default


def emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


def record(packet: dict) -> dict:
    if packet.get("protocol") in ("implementation-lab-v2", "design-validation-v1"):
        assert os.environ["COPILOT_OFFLINE"] == "true"
        assert not any(k in os.environ for k in ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"))
        assert Path(os.environ["COPILOT_PROVIDERS_CONFIG"]).is_file()
    if packet.get("protocol") == "design-validation-v1":
        assert option("--agent") == "review-worker:frontend-design-validator"
        handoff = packet["handoff"]
        return dict(designId=handoff["designId"], revision=handoff["revision"] + (option("--fake-mode") == "stale"),
                    result="no_findings", checked=["flow"], findings=[], missingEvidence=[])
    if packet.get("protocol") == "implementation-lab-v2":
        role = packet["role"]
        assert option("--agent") == "review-worker:implementation-" + role
        value = '<button type="button">Save</button>' if role == "implementer" else "PASS"
        mode = option("--fake-mode")
        if mode == "reject-" + role:
            value = "FAIL"
        if mode == "unsafe":
            value = '<button type="button" onclick="send()">Save</button>'
        return dict(nonce="old" if mode == "stale" else packet["nonce"], value=value,
                    status="DONE_WITH_CONCERNS" if mode == "concerns" else "DONE", reason="fixture assessment")
    if "nonce" in packet:
        assert option("--agent").startswith("review-worker:")
        return {"nonce": packet["nonce"], "role_probe": option("--agent").split(":", 1)[1]}
    if "record" in packet:
        return packet["record"]
    expected = packet["expected"]
    if "pass_id" in expected:
        checks = [
            {"finding_id": item["candidate_id"], "bundle_id": item["bundle_id"],
             "decision": "confirmed", "deduplication_verified": True,
             "reason": "Synthetic validation of the supplied evidence",
             "evidence_refs": item["candidate"]["finding"]["evidence_refs"]}
            for item in packet.get("bundles", [])
        ]
        return {**expected, "valid": True, "verdict_supported": False,
                "checked_ids": packet["required_ids"], "unresolved_ids": [],
                "inspected_raw_ids": packet["raw_ids"],
                "inspected_evidence_ids": packet["evidence_ids"],
                "finding_checks": packet.get("finding_checks", checks),
                "errors": [], "missing_evidence": []}
    cells = [c["cell_id"] if isinstance(c, dict) else c for c in packet["cells"]]
    return {**expected, "status": "completed", "skill_read": True,
            "reviewed_scope": cells, "unreviewed_scope": [], "findings": [],
            "evidence": [], "missing_evidence": [],
            "inspections": {c: "Synthetic before and after check" for c in cells}}


def explore_snapshot():
    server = json.loads(option("--additional-mcp-config"))["mcpServers"]["snapshot"]
    calls = [("list", {}), ("search", {"query": "resetOrder"}),
             ("read", {"path": "store.ts", "start": 1, "end": 4}),
             ("package", {"path": "package.json", "name": "lib"})]
    assert set(option("--available-tools").split(",")) == {"snapshot-" + name for name, _ in calls}
    requests = [dict(jsonrpc="2.0", id=i, method="tools/call", params=dict(name=name, arguments=dict(side="new", **args)))
                for i, (name, args) in enumerate(calls)]
    response = subprocess.run([server["command"], *server["args"]], check=True, capture_output=True,
                              input=b"".join(json.dumps(q).encode() + b"\n" for q in requests))
    for request, line in zip(requests, response.stdout.splitlines(), strict=True):
        name, args = request["params"]["name"], request["params"]["arguments"]
        data = dict(toolCallId=str(request["id"]), mcpServerName="snapshot", mcpToolName=name, arguments=args)
        emit(dict(type="assistant.message", data=dict(content="", toolRequests=[dict(data, name="snapshot-" + name)])))
        emit(dict(type="tool.execution_start", data=dict(data, toolName="snapshot-" + name)))
        text = json.loads(line)["result"]["content"][0]["text"]
        assert "evidence_id" in json.loads(text)
        emit(dict(type="tool.execution_complete", data=dict(toolCallId=data["toolCallId"], success=True,
                                                             result=dict(content=text))))


def acp():
    assert "--stdio" in sys.argv and "--no-auto-login" in sys.argv
    assert os.environ["COPILOT_OFFLINE"] == "true"
    assert not any(k in os.environ for k in ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"))
    config = json.loads(Path(os.environ["COPILOT_PROVIDERS_CONFIG"]).read_bytes())
    models = {m["provider"] + "/" + m["id"]: m for m in config["models"]}
    mid = "auto"
    mode = option("--fake-mode")
    for line in sys.stdin.buffer:
        request = json.loads(line)
        method, params = request["method"], request["params"]
        if mode == "acp-error":
            emit(dict(jsonrpc="2.0", id=request["id"], error=dict(message="fixture-private")))
            return 0
        if mode == "acp-timeout":
            time.sleep(10)
        if method == "initialize":
            result = dict(protocolVersion=1)
        else:
            if method == "session/new":
                assert params == dict(cwd=os.getcwd(), mcpServers=[])
            else:
                assert method == "session/set_config_option" and params["configId"] == "model"
                assert params["sessionId"] == "fixture" and params["value"] in models
                if mode != "acp-stale":
                    mid = params["value"]
            ids = ["auto", "hosted", *models]
            options = [dict(type="select", id="model", currentValue=mid, options=[dict(value=m) for m in ids])]
            levels = models.get(mid, {}).get("capabilities", {}).get("supports", {}).get("reasoning_effort", [])
            if mode == "acp-limits" and method == "session/set_config_option":
                options[0]["options"][ids.index(mid)]["_meta"] = {"limits": {"max_prompt_tokens": 12345}}
                emit(dict(jsonrpc="2.0", method="session/update", params=dict(sessionId="fixture",
                          update=dict(sessionUpdate="usage_update", modelId=mid, size=20000))))
            if mode == "acp-new":
                levels = ["low", "future"] if mid.endswith("/one") else []
            if levels:
                options.append(dict(type="select", id="reasoning_effort", options=[dict(value=v) for v in levels]))
            result = dict(sessionId="fixture", configOptions=options)
        emit(dict(jsonrpc="2.0", method="session/update", params={}))
        emit(dict(jsonrpc="2.0", id=request["id"], result=result))
    return 0


def main() -> int:
    if "--acp" in sys.argv:
        return acp()
    if "--version" in sys.argv:
        print("GitHub Copilot CLI 0.0.0-offline")
        return 0
    if "--help" in sys.argv:
        print("--agent --model --reasoning-effort --plugin-dir --output-format --no-ask-user --no-custom-instructions "
              "--sync-session --available-tools --excluded-tools --deny-tool --disable-builtin-mcps --disable-mcp-server "
              "--additional-mcp-config --allow-tool")
        return 0
    mode = option("--fake-mode", "success")
    if mode == "hang":
        if path := option("--heartbeat"):
            child = """import sys, time
with open(sys.argv[1], 'ab', buffering=0) as log:
    for _ in range(100):
        log.write(b'x')
        time.sleep(.05)
"""
            subprocess.Popen([sys.executable, "-c", child, path])
        print("waiting", flush=True)
        time.sleep(15)
        return 1
    prompt = sys.stdin.buffer.read().decode("utf-8")
    packet = json.loads(prompt.strip().split("\n")[-1])
    if first := option("--fail-once"):
        try:
            Path(first).touch(exist_ok=False)
        except FileExistsError:
            mode = "success"
    errors = {"overflow": "maximum context length exceeded", "rate": "HTTP 429 Rate limit exceeded", "model": "Model unavailable",
              "auth": "Authentication failed, run copilot login", "busy": "503 Service Unavailable"}
    if mode in errors:
        print(errors[mode], file=sys.stderr)
        return 1
    if mode == "rate-event":
        emit({"type": "session.error", "data": {"message": "retry later", "statusCode": 429}})
        return 0
    if mode == "inspect":
        inspected = {"argv": sys.argv, "prompt": prompt, "cwd": os.getcwd(),
                     "home": os.environ["HOME"], "copilot": os.environ["COPILOT_HOME"],
                     "packageCache": os.environ.get("COPILOT_PKG_CACHE_HOME"),
                     "provider": os.environ.get("COPILOT_PROVIDERS_CONFIG"),
                     "offline": os.environ.get("COPILOT_OFFLINE"),
                     "inherited": [k for k in os.environ if k.startswith(("GIT_", "COPILOT_CUSTOM_", "TEST_SECRET"))]}
        packet = {"record": inspected}
    if mode == "empty":
        return 0
    if mode == "malformed":
        print("{not a JSON event}")
        return 0
    if mode == "duplicate":
        print('{"type":"error","type":"assistant.message"}')
    session = str(uuid.uuid4())
    start = {"type": "session.start", "data": {"sessionId": session}}
    emit(start)
    if mode == "explore":
        if packet.get("exploration"):
            explore_snapshot()
        else:
            assert not option("--additional-mcp-config")
    raw = packet["raw"] if isinstance(packet.get("raw"), str) else json.dumps(record(packet), ensure_ascii=False)
    emit({"type": "assistant.message_delta", "data": {"deltaContent": raw if mode == "delta" else "progress"}})
    if mode == "tool":
        emit({"type": "tool.execution_start", "data": {"toolName": "task"}})
    if mode == "subagent":
        emit({"type": "subagent.started", "data": {"agentName": "other"}})
    time.sleep(float(option("--delay", "0")))
    message = {"type": "assistant.message", "data": {"messageId": "1", "content": raw}}
    if mode == "nested":
        message["agentId"] = "unexpected-subagent"
    if mode not in ("delta", "wrong-delta", "only-delta"):
        emit(message)
    if mode == "ambiguous":
        emit(message)
    if mode == "truncated":
        return 0
    if mode in ("saved", "delta", "wrong-delta"):
        folder = Path(os.environ["COPILOT_HOME"]) / "session-state" / session
        folder.mkdir(parents=True)
        metrics = {option("--model"): {"usage": {"inputTokens": 20, "outputTokens": 4, "cacheReadTokens": 8}}}
        shutdown = {"type": "session.shutdown", "data": {"modelMetrics": metrics, "totalNanoAiu": 1234}}
        (folder / "events.jsonl").write_bytes(b"".join(json.dumps(e).encode() + b"\n"
                                                      for e in (start, message, shutdown)))
    elif mode != "missing-usage":
        emit({"type": "assistant.usage", "data": {
            "model": "other" if mode == "switched" else option("--model"),
            "inputTokens": 30, "outputTokens": 10, "cacheReadTokens": 5, "cost": 999,
            "finishReason": "length" if mode == "length" else "stop"}})
        emit({"type": "session.usage_checkpoint", "data": {"totalNanoAiu": 500}})
    emit({"type": "result", "sessionId": "bad" if mode == "wrong-session" else session,
          "exitCode": 1 if mode == "bad-result" else 0, "usage": {}})
    return 1 if mode == "bad-exit" else 0


if __name__ == "__main__":
    sys.exit(main())
