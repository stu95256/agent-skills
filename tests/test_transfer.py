"""Exercise the text-only release without touching the tracked transfer files."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "base64-transfer"))
import transfer


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="技能 transfer ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.encoded = self.output / "transfer.txt"
        self.checksum = self.output / "agent-skills.7z.sha256.txt"
        self.guide = self.put("workflows/review/docs/UBUNTU_REVIEW.zh-TW.md", "部署\r\n")
        for domain in ("frontend", "backend"):
            base = f"plugins/{domain}/"
            self.put(base + "plugin.json", json.dumps({"name": domain, "version": "1.0.0"}))
            for mode in ("staged", "branch"):
                self.put(base + f"skills/{mode}-review-workflow/SKILL.md")
            for script in ("snapshot", "evidence", "preflight", "finalize", "dispatch", "packets", "copilot", "preferences"):
                self.put(base + f"skills/staged-review-workflow/scripts/review_{script}.py")
            for role in ("review", "reviewer", "security-reviewer", "review-validator"):
                flag = "" if role == "review" else "user-invocable: false\n"
                self.put(base + f"com.github.copilot/agents/{domain}-{role}.agent.md",
                         f"---\nname: {domain}-{role}\n{flag}---\n")

    def put(self, rel, data="fixture\n"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode())
        return path

    def test_roundtrip_versions_integrity_and_reproducibility(self):
        for extra in ("extensions/legacy.py", "plugins/frontend/skills/node_modules/a.js",
                      "plugins/backend/skills/__pycache__/b.pyc", "plugins/frontend/.env",
                      "plugins/backend/skills/.cache/c.json", "plugins/frontend/skills/tests/dev.py",
                      "plugins/frontend/skills/bad.vsix", "plugins/debug/plugin.json"):
            self.put(extra, "EXCLUDE_ME")
        transfer.build(self.root, self.output)
        first = self.encoded.read_bytes()
        archive = base64.b64decode(first)
        self.assertEqual(self.checksum.read_text().strip(),
                         hashlib.sha256(archive).hexdigest() + "  agent-skills.7z")
        archive_path = self.root / "bundle.7z"
        archive_path.write_bytes(archive)
        extracted = self.root / "extracted"
        subprocess.run([transfer.seven_zip(), "x", "-y", str(archive_path), f"-o{extracted}"],
                       check=True, stdout=subprocess.DEVNULL)
        files = {p.relative_to(extracted).as_posix(): p.read_bytes()
                 for p in extracted.rglob("*") if p.is_file()}
        self.assertNotIn(b"EXCLUDE_ME", files.values())
        self.assertEqual(files["UBUNTU_REVIEW.zh-TW.md"], "部署\n".encode())
        self.assertEqual(set(json.loads(files["VERSION.json"])["plugins"]), {"frontend", "backend"})
        for domain in ("frontend", "backend"):
            self.assertIn(f"plugins/{domain}/skills/staged-review-workflow/scripts/review_dispatch.py", files)
            reviewer = f"plugins/{domain}/com.github.copilot/agents/{domain}-reviewer.agent.md"
            self.assertIn(b"user-invocable: false\n", files[reviewer])
        sums = files.pop("SHA256SUMS").decode().splitlines()
        self.assertEqual(sums, [f"{hashlib.sha256(files[p]).hexdigest()}  {p}" for p in sorted(files)])
        self.guide.write_bytes("部署\n".encode())
        transfer.verify(self.root, self.output)
        transfer.build(self.root, self.output)
        self.assertEqual(first, self.encoded.read_bytes())

    def test_rejects_stale_data_and_corruption(self):
        transfer.build(self.root, self.output)
        self.guide.write_bytes(b"different")
        with self.assertRaisesRegex(ValueError, "UBUNTU_REVIEW"):
            transfer.verify(self.root, self.output)
        self.guide.write_bytes("部署\n".encode())
        self.encoded.write_bytes(base64.b64encode(b"damaged"))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            transfer.verify(self.root, self.output)

    def test_fails_before_writing_an_incomplete_release(self):
        script = self.root / "plugins/backend/skills/staged-review-workflow/scripts/review_dispatch.py"
        script.unlink()
        with self.assertRaisesRegex(ValueError, "review_dispatch.py"):
            transfer.build(self.root, self.output)
        self.assertFalse(self.encoded.exists())

if __name__ == "__main__":
    unittest.main()
