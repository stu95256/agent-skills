"""Discover the configured BYOK catalog and each model's effort options."""
import re

from . import acp
from .provider import provider_path, _provider
from .runtime import cli_command, worker_directory


def valid_model_id(value):
    part = r"[a-zA-Z0-9][a-zA-Z0-9._:+-]*"
    return len(value) <= 256 and re.fullmatch(part + "/" + part + r"(?:/[a-zA-Z0-9._:+-]+)*", value)


def byok_choices(command=None, *, boundaries=(), excluded=()):
    config = provider_path(boundaries)
    with worker_directory(excluded) as root:
        efforts = acp.discover(command or cli_command(), root, config, valid_model_id)
    if not efforts:
        raise ValueError("no selectable BYOK models. Check providers.json")
    return efforts


def model_limits(model, catalog=None, boundaries=()):
    """Return only validated limits, never credentials or arbitrary provider metadata."""
    active = getattr(catalog, "limits", {}).get(model, {})
    configured = {}
    if model:
        caps = _provider(model, boundaries)["models"][0].get("capabilities")
        if isinstance(caps, dict) and isinstance(caps.get("limits"), dict):
            configured = caps["limits"]
    result = {}
    for key in ("max_context_window_tokens", "max_prompt_tokens"):
        for source, values in (("acp", active), ("providers.json", configured)):
            if type(values.get(key)) is int and values[key] > 0:
                result[key] = values[key]
                result[key + "_source"] = source
                break
    return result
