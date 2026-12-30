"""Build or verify the Ubuntu review bundle using only Python's standard library."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import lzma
import tarfile
from pathlib import Path

ARCHIVE = "agent-skills.tar.xz"
GUIDE = "UBUNTU_REVIEW.zh-TW.md"
DOMAINS = ("backend", "frontend")
EXCLUDE = {"__pycache__", "node_modules", "extensions", "venv", "dist", "tests", "cache"}


def content(path: Path) -> bytes:
    # Generated plugins are text. Normalize Windows checkouts for Linux execution.
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n").encode("utf-8")


def payload(root: Path) -> dict[str, bytes]:
    files = {GUIDE: content(root / "workflows/review/docs" / GUIDE)}
    versions = {}
    for domain in DOMAINS:
        plugin = root / "plugins" / domain
        if plugin.resolve() != plugin.absolute():
            raise ValueError(f"Unexpected linked plugin: {plugin}")
        for path in plugin.rglob("*"):
            rel = path.relative_to(plugin)
            if any(part.startswith(".") or part.lower() in EXCLUDE for part in rel.parts):
                continue
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path}")
            if path.is_dir() or path.suffix.lower() in {".pyc", ".pyo", ".vsix"}:
                continue
            name = path.relative_to(root).as_posix()
            if any(ch in name for ch in "\r\n\\"):
                raise ValueError(f"Invalid bundle path: {name!r}")
            files[name] = content(path)
        required = ["plugin.json", "skills/branch-review-workflow/SKILL.md",
                    "skills/staged-review-workflow/SKILL.md"]
        required.extend(f"skills/staged-review-workflow/scripts/review_{script}.py"
                        for script in ("snapshot", "evidence", "preflight", "finalize",
                                       "copilot", "dispatch", "packets"))
        required.extend(f"com.github.copilot/agents/{domain}-{role}.agent.md"
                        for role in ("review", "reviewer", "security-reviewer", "review-validator"))
        for relpath in required:
            if not files.get(f"plugins/{domain}/{relpath}"):
                raise ValueError(f"Missing or empty runtime file: {plugin / relpath}")
        manifest = json.loads(files[f"plugins/{domain}/plugin.json"])
        versions[domain] = {key: manifest[key] for key in ("name", "version")}

    version = {"format": 1, "plugins": versions}
    files["VERSION.json"] = (json.dumps(version, sort_keys=True, indent=2) + "\n").encode()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(files[path]).hexdigest()}  {path}\n" for path in sorted(files)
    ).encode()
    return files


def checksum(data: bytes) -> str:
    return f"{hashlib.sha256(data).hexdigest()}  {ARCHIVE}"


def build(root: Path, output: Path) -> None:
    files = payload(root)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz", format=tarfile.PAX_FORMAT) as tar:
        # Write the checksum table last so verification diagnoses a stale file by name.
        for path in sorted(files, key=lambda name: (name == "SHA256SUMS", name)):
            data = files[path]
            info = tarfile.TarInfo("agent-skills/" + path)
            info.size = len(data)
            info.mode = 0o755 if data.startswith(b"#!") else 0o644
            tar.addfile(info, io.BytesIO(data))
    archive = buffer.getvalue()
    (output / "transfer.txt").write_bytes(base64.encodebytes(archive))
    (output / f"{ARCHIVE}.sha256.txt").write_bytes((checksum(archive) + "\n").encode())


def verify(root: Path, output: Path) -> int:
    encoded = (output / "transfer.txt").read_bytes()
    archive = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if (output / f"{ARCHIVE}.sha256.txt").read_text("ascii").strip() != checksum(archive):
        raise ValueError("Bundle SHA-256 mismatch")
    # Compare decompressed bytes instead of compressor output across liblzma versions.
    # Never extract paths supplied by an untrusted pull request into the CI workspace.
    files = payload(root)
    expected = {"agent-skills/" + path: data for path, data in files.items()}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
        for member in tar:
            if not member.isfile() or member.name not in expected:
                raise ValueError(f"Unexpected or repeated bundle entry: {member.name!r}")
            data = expected.pop(member.name)
            mode = 0o755 if data.startswith(b"#!") else 0o644
            if member.mode != mode or member.size != len(data) or tar.extractfile(member).read() != data:
                raise ValueError(f"Stale bundle entry: {member.name}")
    if expected:
        raise ValueError(f"Missing bundle entry: {next(iter(expected))}")
    return len(files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "verify"))
    args = parser.parse_args()
    output = Path(__file__).resolve().parent
    root = output.parents[1]
    try:
        if args.command == "build":
            build(root, output)
        count = verify(root, output)
    except (KeyError, OSError, ValueError, tarfile.TarError, lzma.LZMAError) as exc:
        parser.exit(1, f"Transfer error: {exc}\n")
    print(f"Verified {ARCHIVE} SHA-256 and {count} files against generated plugins and guide.")


if __name__ == "__main__":
    main()
