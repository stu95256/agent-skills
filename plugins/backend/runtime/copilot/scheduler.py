"""Schedule worker attempts with bounded concurrency, retries and cancellation."""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
import heapq
import math
from pathlib import Path
import tempfile
import threading
import time

from .usage import METRICS
from .worker import _invoke, _redact


RETRY_DELAY = 3
RATE_DELAY = 60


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
