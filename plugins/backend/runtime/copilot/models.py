"""Discover the configured BYOK catalog and each model's effort options."""
import re

from . import acp
from .provider import provider_path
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
