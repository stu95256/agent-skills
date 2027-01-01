"""Offline controller smoke test. Requires NODE_PATH with fast-check and playwright-core, and CHROMIUM_PATH."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
import implementation_strategy as strategy


class ProbeSmoke(unittest.TestCase):
    def execute(self, rule, source):
        strategy.validate(rule)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / rule["entry"]).write_text(source)
            return subprocess.run(["node", str(strategy.SCRIPT.resolve())], cwd=tmp, timeout=35,
                                  input=json.dumps(rule).encode(), stdout=subprocess.PIPE, check=True).stdout

    def test_property(self):
        rule = dict(kind="property", image="fixture", entry="page.mjs", files=["page.mjs"],
                    transform="normalize", domain="integer", seed=42, runs=100)
        strategy.report(rule, self.execute(rule, "export const normalize = Math.abs"))
        failure = self.execute(rule, "export const normalize = x => x + 1")
        self.assertEqual(failure, self.execute(rule, "export const normalize = x => x + 1"))
        with self.assertRaisesRegex(strategy.Repair, "seed=42 path="):
            strategy.report(rule, failure)
        rule.update(domain="string", inverse="decode")
        strategy.report(rule, self.execute(rule, "export const normalize=encodeURIComponent, decode=decodeURIComponent"))

    def test_browser_visual(self):
        source = """<button onclick="this.innerText='Done'">Save</button>"""
        rule = dict(kind="browser", image="fixture", entry="index.html", files=["index.html"],
                    viewport=dict(width=320, height=480),
                    steps=[dict(action="click", selector="button"), dict(action="focused", selector="button"),
                           dict(action="text", selector="button", value="Done")])
        strategy.report(rule, self.execute(rule, source))
        rule.update(kind="visual", baselineSha256="0"*64)
        first = self.execute(rule, source)
        with self.assertRaises(strategy.Repair):
            strategy.report(rule, first)
        rule.update(baselineSha256=json.loads(first)["screenshotSha256"])
        strategy.report(rule, self.execute(rule, source))
        with self.assertRaises(strategy.Repair):
            strategy.report(rule, self.execute(rule, source + "<style>body{background:red}</style>"))


if __name__ == "__main__":
    unittest.main()
