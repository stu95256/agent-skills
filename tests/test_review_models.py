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
from copilot import acp, models, provider

TOKENS = ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "one", "two")
        self.command = [sys.executable, str(ROOT / "tests/fake_copilot.py")]
        cli = patch.object(models, "cli_command", return_value=self.command)
        cli.start()
        self.addCleanup(cli.stop)
        os.environ.update(REVIEW_MODEL="", REVIEW_VALIDATOR_MODEL="", REVIEW_BYOK="0")
        os.environ.update(dict.fromkeys(TOKENS, "ignored"))

    def test_acp_even_with_tokens_and_legacy_opt_out(self):
        with patch.dict(os.environ, COPILOT_OFFLINE="false"):
            options = dispatch.model_options()
            self.assertEqual("byok", options["source"])
            self.assertEqual(["local/one", "local/two"], options["choices"])
            self.assertNotIn("fixture-private", repr(options))
            cli = provider
            job = dict(model="local/one", providerSha256=cli.provider_identity("local/one"))
            with dispatch.worker_directory() as root:
                env = cli._environment(root, job)
                self.assertEqual("true", env["COPILOT_OFFLINE"])
                self.assertFalse(set(TOKENS).intersection(env))
                copied = json.loads(Path(env["COPILOT_PROVIDERS_CONFIG"]).read_bytes())
                self.assertEqual(["one"], [m["id"] for m in copied["models"]])

    def test_missing_config_never_falls_back(self):
        self.config.unlink()
        with patch.object(models, "cli_command", side_effect=AssertionError), self.assertRaisesRegex(ValueError, "BYOK"):
            dispatch.model_options()

    def test_existing_ids_checked_against_acp(self):
        with patch.dict(os.environ, REVIEW_MODEL="local/one", REVIEW_VALIDATOR_MODEL="local/two"):
            options = dispatch.model_options()
            self.assertEqual([], options["missing"])
            self.assertEqual(("local/one", "local/two", "default", "default"), dispatch.pick_models(options))
        for value in ("auto", "fusion", "FUSION", "one", "local/missing"):
            with patch.dict(os.environ, REVIEW_MODEL=value), self.assertRaisesRegex(ValueError, "REVIEW_MODEL"):
                dispatch.model_options()

    def test_efforts_per_role_and_model(self):
        set_efforts(self.config, one=["low", "high", "--bogus", "high"], two=["high", "max"])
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

    def test_shared_effort_uses_intersection_without_overwriting_presets(self):
        catalog = {"local/one": ["low", "high"], "local/two": ["high", "max"], "local/three": []}
        labels = dict(a="A", b="B", c="C", d="D")
        with patch("sys.stdin", io.StringIO("1 2 3\nall low\nall high\n")), patch("sys.stderr", io.StringIO()):
            selected, levels = dispatch.pick_roles(catalog, labels, {"a": "local/one"}, {"a": "low"})
        self.assertEqual(["local/one", "local/one", "local/two", "local/three"], list(selected.values()))
        self.assertEqual(dict(a="low", b="high", c="high", d="default"), levels)

    def test_cli_levels_override_file_and_never_bleed_between_models(self):
        set_efforts(self.config, one=["medium"], two=["high"])
        choices = dispatch.byok_choices(self.command + ["--fake-mode", "acp-new"])
        self.assertEqual({"local/one": ["low", "future"], "local/two": []}, choices)

    def test_acp_error_or_stale_switch_never_falls_back(self):
        for mode in ("acp-error", "acp-stale"):
            with self.assertRaisesRegex(ValueError, "ACP") as caught:
                dispatch.byok_choices(self.command + ["--fake-mode", mode])
            self.assertNotIn("fixture-private", str(caught.exception))

    def test_acp_timeout(self):
        with dispatch.worker_directory() as root, self.assertRaisesRegex(ValueError, "ACP"):
            acp.discover(self.command + ["--fake-mode", "acp-timeout"], root, self.config,
                                         dispatch.valid_model_id, timeout=.5)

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

    def choose(self, answers):
        prefs = dispatch.preferences
        with patch("sys.stdin", io.StringIO(answers)), patch("sys.stderr", io.StringIO()):
            return prefs.interactive(**prefs.last(dispatch.MODEL_VARS, dispatch.EFFORT_VARS))

    def test_count_menu(self):
        for count, profile in (("1", "light"), ("2", "deep"), ("4", "4"), ("8", "8")):
            selected = self.choose(f"y\n{count}\n1\n2\n2\n3\n10\n")
            self.assertEqual(profile, selected["profile"])
            self.assertEqual(selected, self.choose("n\n"))

    def test_confirm_and_edit_review(self):
        set_efforts(self.config, one=["low", "future"], two=["max"])
        with patch.dict(os.environ, REVIEW_MODEL="local/removed"):
            selected = self.choose("y\n1\n1\nmax\nfuture\n-1\n4\n2\nmax\n4\n0\n5\n120\n")
            self.assertEqual(selected, dict(profile="light", models=dict(primary="local/one", validator="local/two"),
                                            efforts=dict(primary="future", validator="max"),
                                            max_retries=4, max_concurrency=0, launch_interval=120))
            self.assertEqual(self.choose("n\n"), selected)
            self.assertEqual(dispatch.settings.resolve(), dict(max_concurrency=6, launch_interval=0))
            set_efforts(self.config, one=["medium"], two=["max"])
            self.assertEqual(self.choose("n\nmedium\n")["efforts"], dict(primary="medium", validator="max"))

    def test_quick_preserves_workers_and_cancel_is_atomic(self):
        selected = self.choose("y\n2\n1\n0\n2\n9\n0\n")
        with patch.object(dispatch.preferences, "byok_choices", side_effect=AssertionError):
            quick = self.choose("y\nq\n")
            self.assertEqual(dict(selected, profile="quick"), quick)
            self.assertEqual(self.choose("n\n"), quick)
        with self.assertRaisesRegex(ValueError, "cancelled"):
            self.choose("y\n1\n2\n1\n1\n6\n\n")
        self.assertEqual(self.choose("n\n"), quick)

    def test_legacy_settings_default_to_two_retries(self):
        previous = self.choose("n\n1\n2\n")
        self.assertEqual(2, previous.pop("max_retries"))
        dispatch.preferences.path().write_text(json.dumps(previous))
        self.assertEqual(2, self.choose("n\n")["max_retries"])

    def test_save_rejects_unknown_selections(self):
        selected = self.choose("n\n1\n2\n")
        prefs = dispatch.preferences
        for key, invalid in (("max_retries", -1), ("max_retries", True), ("max_retries", "2"),
                             ("max_concurrency", 1), ("launch_interval", 15), ("profile", "other"),
                             ("models", dict(primary="local/removed", validator="local/two")),
                             ("efforts", dict(primary="high", validator="default"))):
            with self.assertRaises(ValueError):
                prefs.save({**selected, key: invalid}, selected, {"local/one": [], "local/two": []})
        self.assertEqual(json.loads(prefs.path().read_bytes()), selected)

    def test_no_terminal_does_not_wait_or_pollute_output(self):
        proc = subprocess.run([sys.executable, dispatch.__file__, "models", "--pick"],
                              input=b"", capture_output=True, timeout=10)
        self.assertNotEqual(0, proc.returncode)
        self.assertEqual(b"", proc.stdout)
        self.assertEqual("Incomplete", json.loads(proc.stderr)["verdict"])
