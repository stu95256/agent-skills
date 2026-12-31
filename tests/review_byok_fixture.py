"""Private static model catalog for offline review tests."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch


def configure_byok(case, *ids):
    temp = tempfile.TemporaryDirectory()
    case.addCleanup(temp.cleanup)
    home = Path(temp.name).resolve()
    # Keep offline fixtures fast. Scheduling tests exercise the production defaults separately.
    prefs = home / ".config/agent-skills/dispatch.json"
    prefs.parent.mkdir(parents=True)
    prefs.write_text(json.dumps({"launch_interval": 0}))
    config = home / ".copilot/providers.json"
    config.parent.mkdir()
    config.write_text(json.dumps({
        "providers": [dict(name="local", type="openai", baseUrl="http://fixture.invalid/v1", apiKey="fixture-private")],
        "models": [dict(provider="local", id=mid, name="Demo", capabilities={"supports": {}}) for mid in ids]
    }))
    config.chmod(0o600)
    for change in (patch.object(Path, "home", return_value=home), patch.dict(os.environ)):
        change.start()
        case.addCleanup(change.stop)
    os.environ.pop("COPILOT_PROVIDERS_CONFIG", None)
    os.environ.pop("REVIEW_EFFORT", None)
    os.environ.pop("REVIEW_VALIDATOR_EFFORT", None)
    return config


def set_efforts(config, **levels):
    data = json.loads(config.read_bytes())
    for model in data["models"]:
        model["capabilities"]["supports"] = dict(reasoning_effort=levels.get(model["id"], []),
                                                 adaptive_thinking=True, unknown="do-not-copy")
    config.write_text(json.dumps(data))
