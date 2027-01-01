"""Resolve controller resources from the source tree or a standalone plugin."""
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
if ENGINE.name == "engine":
    workflows = ENGINE.parents[1]
    RUNTIME = workflows.parent / "shared/runtime"
    SPEC = ENGINE.parent / "docs/implementation-v2"
    DESIGN = workflows / "design/skills/frontend-design-workflow/references/handoff.schema.json"
else:
    # A deployed skill must never search outside its own plugin for missing files.
    PLUGIN = ENGINE.parents[2]
    RUNTIME = PLUGIN / "runtime"
    SPEC = ENGINE.parent / "references"
    DESIGN = PLUGIN / "skills/frontend-design-workflow/references/handoff.schema.json"
