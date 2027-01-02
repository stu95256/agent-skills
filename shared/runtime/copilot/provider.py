"""Scope each isolated worker to its selected BYOK provider and model."""
import os
from pathlib import Path
import re
import sys

from .codec import canonical_json, digest, load_object


def _provider_path():
    home = Path(os.getenv("COPILOT_HOME") or Path.home() / ".copilot")
    return Path(os.getenv("COPILOT_PROVIDERS_CONFIG") or home / "providers.json")


def provider_configured():
    return _provider_path().is_file()


def provider_path(boundaries=()):
    path = _provider_path()
    home = Path.home().resolve()
    trusted = [home / ".copilot", home / ".config/agent-skills"]
    if os.getenv("COPILOT_HOME"):
        custom = Path(os.environ["COPILOT_HOME"])
        if custom.is_absolute() and custom.is_relative_to(home) and custom != home:
            trusted.append(custom)
    if (not path.is_absolute()
            or not any(path.is_relative_to(base) for base in trusted)
            or not path.is_file() or path.resolve(strict=True) != path
            or any(path.is_relative_to(directory) for directory in boundaries)):
        raise ValueError("BYOK needs a trusted ~/.copilot/providers.json or absolute COPILOT_PROVIDERS_CONFIG")
    info = path.stat()
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError("BYOK configuration must be private to this account (chmod 600)")
    return path


def _provider(model: str, boundaries=()) -> dict:
    """Scope a worker to one provider. CLI owns endpoint and capability interpretation."""
    if "/" not in model:
        raise ValueError("BYOK requires a configured provider/id")
    name, _, model_id = model.partition("/")
    path = provider_path(boundaries)
    try:
        config = load_object(path.read_text(encoding="utf-8-sig"))
        provider, = [p for p in config["providers"] if p["name"] == name]
        selected, = [m for m in config["models"] if m["provider"] == name and m["id"] == model_id]
        if not name or not model_id or "command" in provider or "apiKeyHelper" in provider:
            raise ValueError
        return {"providers": [provider], "models": [selected]}
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        raise ValueError("invalid or unavailable BYOK provider/model configuration") from None


def check_effort(effort, levels=None):
    if (not isinstance(effort, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", effort)
            or (levels is not None and effort != "default" and effort not in levels)):
        raise ValueError("unsupported reasoning effort for BYOK model. Check the Copilot ACP catalog")
    return effort


def provider_identity(model: str, boundaries=(), *, effort="default", catalog=None) -> str:
    if catalog is not None and model not in catalog:
        raise ValueError("model is not available in the Copilot BYOK catalog")
    check_effort(effort, catalog[model] if catalog is not None else None)
    return digest(canonical_json(_provider(model, boundaries)))


def _package_cache() -> Path:
    # Copilot loads executable code here. Never inherit a caller-supplied
    # package path or follow links into a checkout or another account.
    path = Path.home().resolve(strict=True)
    for name in (".cache", "agent-skills", "copilot", "pkg"):
        path /= name
        path.mkdir(mode=0o700, exist_ok=True)
        info = path.stat()
        forbidden = 0o077 if name == "copilot" else 0o022
        if path.resolve(strict=True) != path or info.st_uid != os.getuid() or info.st_mode & forbidden:
            raise ValueError(f"unsafe Copilot package cache directory: {path}")
    return path.parent


def _base_environment(root: Path) -> dict:
    # Do not inherit the coordinator's session, custom skills, prompts, Git
    # overrides, provider, startup scripts or unrelated credentials.
    keep = ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "LANG", "LC_ALL",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "HTTPS_PROXY", "NO_PROXY")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    home = root / "home"
    home.mkdir()
    # Only share CLI packages. Copilot owns pkg/<platform>/<version> and
    # publishes completed extractions atomically. All session caches stay local.
    if sys.platform.startswith("linux"):
        env["COPILOT_PKG_CACHE_HOME"] = str(_package_cache())
    env.update(HOME=str(home), USERPROFILE=str(home), COPILOT_HOME=str(home / ".copilot"),
               TMPDIR=str(root), TEMP=str(root), TMP=str(root), COPILOT_AUTO_UPDATE="false")
    return env


def _environment(root: Path, job: dict) -> dict:
    provider = _provider(job["model"])
    check_effort(job.get("effort", "default"))
    env = _base_environment(root)
    home = Path(env["HOME"])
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
    return env
