# /// script
# dependencies = ["jsonschema==4.26.0"]
# ///
"""Run independently with uv run tests/test_design_handoff.py."""

import json
import unittest
from pathlib import Path

try:
    from jsonschema import Draft202012Validator
except ModuleNotFoundError:
    Draft202012Validator = None


@unittest.skipUnless(Draft202012Validator, "Run uv run tests/test_design_handoff.py for schema checks")
class DesignHandoffTests(unittest.TestCase):
    def test_exchange_states(self):
        folder = Path(__file__).resolve().parents[1] / "workflows/design/skills/frontend-design-workflow/references"
        schema = json.loads((folder / "handoff.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        paused = json.loads((folder / "example.json").read_text(encoding="utf-8"))
        self.assertIn(paused["decisions"][0]["id"], paused["acceptance"][0])
        waiting = dict(paused, revision=3, status="awaiting_approval", questions=[])
        approved = dict(waiting, status="approved", approval="User approved revision 3")
        operation = dict(
            action="Clear filters", contract="GET /orders", projectPattern="useOrders",
            mapping="Keep sort and omit filters", lifecycle="Reset page and discard stale responses",
            evidenceIds=["P1", "B1"], status="verified",
        )
        sources = [
            dict(id="P1", source="shop", locator="orders.ts#useOrders", observation="Sort persists"),
            dict(id="B1", source="API", locator="GET /orders", observation="Sort allowed without filters"),
        ]
        unresolved = dict(operation, status="unresolved", evidenceIds=["P1"], contract="API denied")
        validator.validate(dict(paused, apiIntegrations=[unresolved], evidence=sources[:1]))
        validator.validate(dict(approved, apiIntegrations=[operation], evidence=sources))
        for packet in (paused, waiting, approved):
            validator.validate(packet)
        for packet in (
            dict(waiting, apiIntegrations=[unresolved]),
            dict(approved, apiIntegrations=[operation, unresolved]),
            dict(approved, apiIntegrations=[dict(operation, evidenceIds=["P1"])]),
            dict(approved, apiIntegrations=[dict(operation, evidenceIds=["P1", "P1"])]),
            dict(approved, apiIntegrations=[dict(operation, projectPattern=" ")]),
            dict(paused, questions=[]),
            dict(paused, approval="A"),
            dict(waiting, questions=paused["questions"]),
            dict(approved, questions=paused["questions"]),
            dict(approved, approval=None),
            dict(approved, approval=" "),
            dict(approved, evidence=[]),
            dict(approved, acceptance=[]),
            dict(approved, schemaVersion=2),
            dict(approved, revision=0),
        ):
            with self.subTest(packet=packet):
                self.assertFalse(validator.is_valid(packet))


if __name__ == "__main__":
    unittest.main()
