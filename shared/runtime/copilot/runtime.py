"""Resolve and probe standalone Copilot in a private working directory."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .provider import _base_environment
from .worker import REQUIRED_FLAGS


def cli_command(path=None):
    if path:
        if not Path(path).is_absolute():
            raise ValueError("provide an absolute --cli path to standalone Copilot")
        return _binary(path)
    path = shutil.which("copilot")
    if os.name == "nt" and path and "copilot-shim" in path.lower():
        # The VS Code shim can shadow the standalone npm installation.
        package = Path.home() / "AppData/Roaming/npm/node_modules/@github/copilot/node_modules/@github"
        for arch in ("x64", "arm64"):
            binary = package / f"copilot-win32-{arch}/copilot.exe"
            if binary.is_file():
                path = str(binary)
                break
    return _binary(path)


def _binary(path):
    path = str(Path(path).resolve(strict=True)) if path else ""
    if (not path or not Path(path).is_file() or "copilot-shim" in path.lower()
            or (os.name == "nt" and Path(path).suffix.lower() != ".exe")
            or "vs code" in path.lower() or "vscode" in path.lower() or Path(path).suffix.lower() in {".cmd", ".bat"}):
        raise ValueError("Standalone Copilot CLI required (check PATH, VS Code shims are unsupported)")
    return [path]


@contextmanager
def _package_probe(cache):
    # Serialize Linux stage preflights across dispatchers, never the workers.
    # Closing the descriptor also releases the lock after a failed probe.
    if cache is None:
        yield
        return
    import fcntl
    fd = os.open(cache, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def cli_info(command, cwd, *, require_effort=False, require_snapshot=False):
    env = _base_environment(cwd)
    env["COPILOT_OFFLINE"] = "true"

    def probe(flag):
        result = subprocess.run([*command, flag], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=30, check=True)
        return result.stdout.decode("utf-8").strip()
    with _package_probe(env.get("COPILOT_PKG_CACHE_HOME")):
        version = probe("--version")
    flags = set(re.findall(r"--[a-z][a-z0-9-]+", probe("--help")))
    required_flags = set(REQUIRED_FLAGS)
    if require_effort:
        required_flags.add("--reasoning-effort")
    if require_snapshot:
        required_flags.update(("--additional-mcp-config", "--allow-tool"))
    missing = sorted(required_flags - flags)
    if not version or missing:
        raise ValueError(f"Copilot CLI capability check failed, missing flags: {missing}")
    return dict(version=version, supportsEffort="--reasoning-effort" in flags)


def check_cli(command, cwd, *, require_effort=False, require_snapshot=False):
    return cli_info(command, cwd, require_effort=require_effort, require_snapshot=require_snapshot)["version"]


@contextmanager
def worker_directory(excluded=()):
    # Keep transient provider secrets separate from exported evidence, even on a crash.
    parent = Path(tempfile.gettempdir()).resolve()
    if any(parent.is_relative_to(path) for path in excluded):
        raise ValueError("choose a private TMPDIR outside checkout, Git and evidence directories")
    for path in (parent, *parent.parents):
        if any((path / item).exists() for item in (".github/agents", ".claude/agents", ".git")):
            raise ValueError("worker TMPDIR must be outside projects and agent discovery roots")
    with tempfile.TemporaryDirectory(prefix="copilot-worker-", dir=parent) as temp:
        yield Path(temp)
