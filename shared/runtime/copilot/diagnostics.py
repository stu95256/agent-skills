"""Privacy-conscious, per-invocation diagnostic records for workflow CLIs."""
import functools
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

_current = None
_lock = threading.Lock()


def event(name, **fields):
    """Append only explicitly supplied, non-content metadata; never disrupt a run."""
    if _current is None:
        return
    record = {"time": datetime.now(timezone.utc).isoformat(), "event": name, **fields}
    try:
        with _lock:
            with _current.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=True) + "\n")
    except OSError:
        pass


def logged(workflow, commands):
    def decorate(func):
        @functools.wraps(func)
        def run(*args, **kwargs):
            global _current
            previous = _current
            argv = args[0] if args and args[0] is not None else sys.argv[1:]
            command = argv[0] if argv and argv[0] in commands else "unknown"
            started = time.monotonic()
            try:
                directory = Path(os.environ.get("AGENT_SKILLS_LOG_DIR", Path.home() / ".local/state/agent-skills/logs"))
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                path = directory / (workflow + "-" + uuid.uuid4().hex + ".jsonl")
                fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                os.close(fd)
                _current = path
            except (OSError, ValueError):
                _current = None
                print("Warning: workflow diagnostic log unavailable", file=sys.stderr)
            event("start", workflow=workflow, command=command)
            try:
                result = func(*args, **kwargs)
            except BaseException as exc:
                code = exc.code if isinstance(exc, SystemExit) and isinstance(exc.code, int) else 1
                event("finish", status="error", exit_code=code, error_type=type(exc).__name__,
                      duration_ms=round((time.monotonic() - started) * 1000))
                raise
            else:
                code = result if isinstance(result, int) else 0
                event("finish", status="success" if code == 0 else "error", exit_code=code,
                      duration_ms=round((time.monotonic() - started) * 1000))
                return result
            finally:
                _current = previous
        return run
    return decorate
