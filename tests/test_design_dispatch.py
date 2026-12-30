"""Offline BYOK design validation tests."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from review_byok_fixture import configure_byok, set_efforts

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workflows/design/skills/frontend-design-workflow/scripts"))
import design_dispatch as dispatch


class DesignDispatchTests(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "demo")
        set_efforts(self.config, demo=["low", "high"])
        self.packet = dispatch.read_input(dispatch.SKILL / "references/example.json")
        self.command = [sys.executable, str(ROOT / "tests/fake_copilot.py")]

    def test_isolated_validation(self):
        with patch.dict(os.environ, GH_TOKEN="ignored", REVIEW_BYOK="0"):
            result = dispatch.validate(self.packet, {"E1": "fixture"}, "local/demo", "high", command=self.command)
        self.assertEqual("high", result["effort"])
        self.assertEqual(self.packet["revision"], result["report"]["revision"])
        self.assertEqual("no_findings", result["report"]["result"])

    def test_stale_revision(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            dispatch.validate(self.packet, {}, "local/demo", command=self.command + ["--fake-mode", "stale"])

    def test_no_fallback_or_unsupported_level(self):
        with patch.object(dispatch, "cli_command", side_effect=AssertionError):
            for model, level in (("demo", "low"), ("local/missing", "default"), ("local/demo", "max")):
                with self.assertRaises(ValueError):
                    dispatch.validate(self.packet, {}, model, level)
            self.config.unlink()
            with patch.dict(os.environ, GH_TOKEN="ignored"), self.assertRaisesRegex(ValueError, "BYOK"):
                dispatch.validate(self.packet, {}, "local/demo")
