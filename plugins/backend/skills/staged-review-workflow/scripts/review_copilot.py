"""Apply review evidence boundaries to the shared Copilot runtime."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = (ROOT.parents[1] / "shared/runtime" if ROOT.parent.name == "workflows" and ROOT.name == "review"
           else ROOT / "runtime")
sys.path.insert(0, str(RUNTIME))
from copilot import models, runtime
from copilot.provider import provider_identity


def excluded_paths(store):
    return (store.root, *store.boundaries) if store else ()


def worker_directory(store=None):
    return runtime.worker_directory(excluded_paths(store))


def byok_choices(command=None, store=None):
    return models.byok_choices(command, boundaries=store.boundaries if store else (), excluded=excluded_paths(store))
