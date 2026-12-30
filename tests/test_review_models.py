"""Catalog and picker tests never invoke an installed CLI."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workflows/review/skills/staged-review-workflow/scripts"))
import review_dispatch as dispatch

FAKE = [sys.executable, str(ROOT / "tests/fake_copilot.py")]


class ModelTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, REVIEW_MODEL="", REVIEW_VALIDATOR_MODEL="", REVIEW_BYOK="",
                         COPILOT_GITHUB_TOKEN="fake-catalog-token", GH_TOKEN="", GITHUB_TOKEN="", TEST_SECRET="hidden")
        env.start()
        self.addCleanup(env.stop)

    def test_existing_ids_do_not_query_cli(self):
        with patch.dict(os.environ, REVIEW_MODEL="one", REVIEW_VALIDATOR_MODEL="two"), \
                patch.object(dispatch, "cli_command", side_effect=AssertionError):
            options = dispatch.model_options()
            self.assertEqual([], options["missing"])
            self.assertEqual(("one", "two"), dispatch.pick_models(options))
        for value in ("auto", "fusion", "FUSION"):
            with patch.dict(os.environ, REVIEW_MODEL=value), self.assertRaisesRegex(ValueError, "REVIEW_MODEL"):
                dispatch.model_options(FAKE)

    def test_early_exit_with_inherited_stdout_does_not_block(self):
        start = time.monotonic()
        with dispatch.worker_directory() as root:
            try:
                with self.assertRaisesRegex(ValueError, "models.list"):
                    dispatch.review_copilot.github_models(FAKE + ["--fake-mode", "inherited"], root, timeout=2)
                self.assertLess(time.monotonic() - start, 4)
            finally:
                # Release the fake descendant's inherited Windows directory handle before cleanup.
                (root / "release").touch()
                for _ in range(100):
                    if (root / "done").exists():
                        break
                    time.sleep(.03)
                self.assertTrue((root / "done").exists())
                time.sleep(.2)

    def test_catalog_and_one_or_two_numbers(self):
        options = dispatch.model_options(FAKE)
        self.assertEqual(["one", "two"], options["choices"])
        for answer, selected in [("0\n3\n1\n", ("one", "one")), ("2 1\n", ("two", "one"))]:
            with patch("sys.stdin", io.StringIO(answer)), patch("sys.stderr", io.StringIO()):
                self.assertEqual(selected, dispatch.pick_models(options))

    def test_preserve_partial_settings_and_cancel(self):
        for key, expected in [("REVIEW_MODEL", ("set", "two")), ("REVIEW_VALIDATOR_MODEL", ("two", "set"))]:
            with patch.dict(os.environ, {key: "set"}), patch("sys.stderr", io.StringIO()):
                options = dispatch.model_options(FAKE)
                self.assertEqual(1, len(options["missing"]))
                with patch("sys.stdin", io.StringIO("2\n")):
                    self.assertEqual(expected, dispatch.pick_models(options))
                with patch("sys.stdin", io.StringIO("\n")), self.assertRaisesRegex(ValueError, "cancelled"):
                    dispatch.pick_models(options)

    def test_lookup_failure_no_secrets_or_fallback(self):
        for mode in ("failure", "empty"):
            with self.assertRaises(ValueError) as caught:
                dispatch.model_options(FAKE + ["--fake-mode", mode])
            self.assertNotIn("fake-catalog-token", str(caught.exception))
        with patch.dict(os.environ, COPILOT_GITHUB_TOKEN=""), self.assertRaisesRegex(ValueError, "TOKEN"):
            dispatch.model_options(FAKE)
        with dispatch.worker_directory() as root, self.assertRaisesRegex(ValueError, "models.list"):
            dispatch.review_copilot.github_models(FAKE + ["--fake-mode", "timeout"], root, timeout=.3)

    def test_no_terminal_does_not_wait_or_pollute_output(self):
        proc = subprocess.run([sys.executable, dispatch.__file__, "models", "--pick"],
                              input=b"", capture_output=True, timeout=10)
        self.assertNotEqual(0, proc.returncode)
        self.assertEqual(b"", proc.stdout)
        self.assertEqual("Incomplete", json.loads(proc.stderr)["verdict"])
