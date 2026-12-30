"""Catalog and picker tests never invoke an installed CLI."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from review_byok_fixture import configure_byok, set_efforts

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workflows/review/skills/staged-review-workflow/scripts"))
import review_dispatch as dispatch

TOKENS = ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "one", "two")
        os.environ.update(REVIEW_MODEL="", REVIEW_VALIDATOR_MODEL="", REVIEW_BYOK="0")
        os.environ.update(dict.fromkeys(TOKENS, "ignored"))

    def test_only_local_catalog_even_with_tokens_and_legacy_opt_out(self):
        with patch.object(dispatch, "cli_command", side_effect=AssertionError):
            options = dispatch.model_options()
            self.assertEqual("byok", options["source"])
            self.assertEqual(["local/one", "local/two"], options["choices"])
            self.assertNotIn("fixture-private", repr(options))
            cli = dispatch.review_copilot
            job = dict(model="local/one", providerSha256=cli.provider_identity("local/one"))
            with dispatch.worker_directory() as root:
                env = cli._environment(root, job, [])
                self.assertEqual("true", env["COPILOT_OFFLINE"])
                self.assertFalse(set(TOKENS).intersection(env))
                copied = json.loads(Path(env["COPILOT_PROVIDERS_CONFIG"]).read_bytes())
                self.assertEqual([dict(provider="local", id="one")], copied["models"])

    def test_missing_config_never_falls_back(self):
        self.config.unlink()
        with patch.object(dispatch, "cli_command", side_effect=AssertionError), self.assertRaisesRegex(ValueError, "BYOK"):
            dispatch.model_options()

    def test_existing_ids_do_not_query_cli(self):
        with patch.dict(os.environ, REVIEW_MODEL="local/one", REVIEW_VALIDATOR_MODEL="local/two"), \
                patch.object(dispatch, "cli_command", side_effect=AssertionError):
            options = dispatch.model_options()
            self.assertEqual([], options["missing"])
            self.assertEqual(("local/one", "local/two", "default", "default"), dispatch.pick_models(options))
        for value in ("auto", "fusion", "FUSION", "one", "local/missing"):
            with patch.dict(os.environ, REVIEW_MODEL=value), self.assertRaisesRegex(ValueError, "REVIEW_MODEL"):
                dispatch.model_options()

    def test_efforts_per_role_and_model(self):
        set_efforts(self.config, one=["low", "high", "bogus", "high"], two=["high", "max"])
        options = dispatch.model_options()
        self.assertEqual({"local/one": ["low", "high"], "local/two": ["high", "max"]}, options["efforts"])
        with patch("sys.stdin", io.StringIO("1 2\nmax\n2\nmax\n")), patch("sys.stderr", io.StringIO()):
            self.assertEqual(("local/one", "local/two", "low", "max"), dispatch.pick_models(options))
        with patch.dict(os.environ, REVIEW_MODEL="local/one", REVIEW_VALIDATOR_MODEL="local/one",
                        REVIEW_EFFORT="high"), patch("sys.stderr", io.StringIO()):
            with patch("sys.stdin", io.StringIO("default\n")):
                self.assertEqual(("local/one", "local/one", "high", "default"),
                                 dispatch.pick_models(dispatch.model_options()))
            with patch("sys.stdin", io.StringIO("\n")), self.assertRaisesRegex(ValueError, "cancelled"):
                dispatch.pick_models(dispatch.model_options())
            os.environ["REVIEW_VALIDATOR_EFFORT"] = "max"
            with self.assertRaisesRegex(ValueError, "effort"):
                dispatch.model_options()

    def test_catalog_and_one_or_two_numbers(self):
        options = dispatch.model_options()
        self.assertEqual(["local/one", "local/two"], options["choices"])
        for answer, selected in [("0\n3\n1\n", ("local/one", "local/one")), ("2 1\n", ("local/two", "local/one"))]:
            with patch("sys.stdin", io.StringIO(answer)), patch("sys.stderr", io.StringIO()):
                self.assertEqual((*selected, "default", "default"), dispatch.pick_models(options))

    def test_preserve_partial_settings_and_cancel(self):
        for key, expected in [("REVIEW_MODEL", ("local/one", "local/two")), ("REVIEW_VALIDATOR_MODEL", ("local/two", "local/one"))]:
            with patch.dict(os.environ, {key: "local/one"}), patch("sys.stderr", io.StringIO()):
                options = dispatch.model_options()
                self.assertEqual(1, len(options["missing"]))
                with patch("sys.stdin", io.StringIO("2\n")):
                    self.assertEqual((*expected, "default", "default"), dispatch.pick_models(options))
                with patch("sys.stdin", io.StringIO("\n")), self.assertRaisesRegex(ValueError, "cancelled"):
                    dispatch.pick_models(options)

    def test_no_terminal_does_not_wait_or_pollute_output(self):
        proc = subprocess.run([sys.executable, dispatch.__file__, "models", "--pick"],
                              input=b"", capture_output=True, timeout=10)
        self.assertNotEqual(0, proc.returncode)
        self.assertEqual(b"", proc.stdout)
        self.assertEqual("Incomplete", json.loads(proc.stderr)["verdict"])
