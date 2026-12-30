"""Exercise the text-only release without touching the tracked transfer files."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import tarfile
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
        self.checksum = self.output / "agent-skills.tar.xz.sha256.txt"
        self.guide = self.put("workflows/review/docs/UBUNTU_REVIEW.zh-TW.md", "部署\r\n")
        for domain in ("frontend", "backend"):
            base = f"plugins/{domain}/"
            self.put(base + "plugin.json", json.dumps({"name": domain, "version": "1.0.0"}))
            for mode in ("staged", "branch"):
                self.put(base + f"skills/{mode}-review-workflow/SKILL.md")
            for script in ("snapshot", "evidence", "preflight", "finalize", "dispatch", "packets", "copilot"):
                self.put(base + f"skills/staged-review-workflow/scripts/review_{script}.py")
            for role in ("review", "reviewer", "security-reviewer", "review-validator"):
                self.put(base + f"com.github.copilot/agents/{domain}-{role}.agent.md")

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
                         hashlib.sha256(archive).hexdigest() + "  agent-skills.tar.xz")
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as package:
            self.assertTrue(all(m.isfile() and m.name.startswith("agent-skills/") for m in package))
            files = {m.name.removeprefix("agent-skills/"): package.extractfile(m).read() for m in package}
        self.assertNotIn(b"EXCLUDE_ME", files.values())
        self.assertEqual(files["UBUNTU_REVIEW.zh-TW.md"], "部署\n".encode())
        self.assertEqual(set(json.loads(files["VERSION.json"])["plugins"]), {"frontend", "backend"})
        for domain in ("frontend", "backend"):
            self.assertIn(f"plugins/{domain}/skills/staged-review-workflow/scripts/review_dispatch.py", files)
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

    def test_rejects_unexpected_or_repeated_members_even_when_checksum_matches(self):
        for name in ("../extra", "agent-skills/UBUNTU_REVIEW.zh-TW.md"):
            with self.subTest(name=name):
                output = io.BytesIO()
                with tarfile.open(fileobj=output, mode="w:xz") as tar:
                    for entry in ("agent-skills/UBUNTU_REVIEW.zh-TW.md", name):
                        data = transfer.content(self.guide)
                        info = tarfile.TarInfo(entry)
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
                self.encoded.write_bytes(base64.encodebytes(output.getvalue()))
                self.checksum.write_text(transfer.checksum(output.getvalue()), encoding="ascii")
                with self.assertRaisesRegex(ValueError, "Unexpected or repeated"):
                    transfer.verify(self.root, self.output)


if __name__ == "__main__":
    unittest.main()
