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


def main() -> int:
    if "--headless" in sys.argv:
        assert "--stdio" in sys.argv and "--no-auto-login" in sys.argv and "--no-auto-update" in sys.argv
        assert os.environ[option("--auth-token-env")] == "fake-catalog-token"
        assert "fake-catalog-token" not in sys.argv and "TEST_SECRET" not in os.environ
        assert not any(arg.startswith(("--prompt", "--agent", "--model", "--plugin-dir")) for arg in sys.argv)
        stream = sys.stdin.buffer
        def request(number, method):
            size = int(stream.readline().split(b":")[1])
            assert stream.readline() == b"\r\n"
            assert json.loads(stream.read(size)) == dict(jsonrpc="2.0", method=method, params={}, id=number)
        def frame(**fields):
            data = json.dumps(dict(jsonrpc="2.0", **fields), ensure_ascii=False).encode()
            sys.stdout.buffer.write(f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
            sys.stdout.buffer.flush()
        mode = option("--fake-mode")
        request(1, "connect")
        frame(id=1, result=dict(ok=True, protocolVersion=4, version="fake"))
        request(2, "models.list")
        if mode == "timeout":
            time.sleep(30)
        elif mode == "inherited":
            child = """import pathlib, time
for _ in range(200):
    if pathlib.Path('release').exists():
        break
    time.sleep(.03)
pathlib.Path('done').touch()
"""
            subprocess.Popen([sys.executable, "-c", child],
                             stdin=subprocess.DEVNULL, stdout=sys.stdout)
            return 0
        elif mode == "failure":
            frame(id=2, error={"message": "fake-catalog-token"})
        else:
            frame(method="notice", params={})
            rows = [dict(id="one", name="中文", policy=dict(state="enabled")), dict(id="two"),
                    dict(id="one"), dict(id="auto"), dict(id="fusion"), dict(id="third", utility=True),
                    dict(id="blocked", policy=dict(state="disabled")), dict(id="unknown", policy=dict(state="unconfigured")),
                    dict(id="evil/one"), dict(id="bad;cmd"), dict(id="\n")]
            frame(id=2, result=dict(models=[] if mode == "empty" else rows))
        # The client must read the response before closing stdin.
        stream.read()
        return 0
    if "--version" in sys.argv:
        print("GitHub Copilot CLI 0.0.0-offline")
        return 0
    if "--help" in sys.argv:
        print("--agent --model --reasoning-effort --plugin-dir --output-format --no-ask-user --no-custom-instructions "
              "--sync-session --available-tools --excluded-tools --deny-tool --disable-builtin-mcps --disable-mcp-server")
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
    errors = {"rate": "HTTP 429 Rate limit exceeded", "model": "Model unavailable",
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
                     "provider": os.environ.get("COPILOT_PROVIDERS_CONFIG"),
                     "offline": os.environ.get("COPILOT_OFFLINE"),
                     "inherited": [k for k in os.environ if k.startswith(("GIT_", "COPILOT_CUSTOM_", "TEST_SECRET"))]}
        packet = {"record": inspected}
    if mode == "leak":
        if config := os.getenv("COPILOT_PROVIDERS_CONFIG"):
            print(json.loads(Path(config).read_bytes())["providers"][0]["apiKey"], file=sys.stderr)
        else:
            print(os.environ["COPILOT_GITHUB_TOKEN"], file=sys.stderr)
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
