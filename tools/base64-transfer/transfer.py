"""Build or verify the Ubuntu review bundle using 7-Zip."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ARCHIVE = "agent-skills.7z"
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
                                       "copilot", "dispatch", "packets", "preferences"))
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


def seven_zip() -> str:
    executable = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
    if not executable and Path("C:/Program Files/7-Zip/7z.exe").is_file():
        executable = "C:/Program Files/7-Zip/7z.exe"
    if not executable:
        raise ValueError("7-Zip not found; install 7z and add it to PATH")
    return executable


def build(root: Path, output: Path) -> None:
    files = payload(root)
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary) / "files"
        stage.mkdir()
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if data.startswith(b"#!"):
                path.chmod(0o755)
        archive_path = Path(temporary) / ARCHIVE
        subprocess.run([seven_zip(), "a", "-t7z", "-mtc=off", "-mtm=off", "-mta=off", str(archive_path), "."],
                       cwd=stage, check=True, stdout=subprocess.DEVNULL)
        archive = archive_path.read_bytes()
    (output / "transfer.txt").write_bytes(base64.encodebytes(archive))
    (output / f"{ARCHIVE}.sha256.txt").write_bytes((checksum(archive) + "\n").encode())


def verify(root: Path, output: Path) -> int:
    encoded = (output / "transfer.txt").read_bytes()
    archive = base64.b64decode(b"".join(encoded.splitlines()), validate=True)
    if (output / f"{ARCHIVE}.sha256.txt").read_text("ascii").strip() != checksum(archive):
        raise ValueError("Bundle SHA-256 mismatch")
    files = payload(root)
    with tempfile.TemporaryDirectory() as temporary:
        archive_path = Path(temporary) / ARCHIVE
        archive_path.write_bytes(archive)
        extracted = Path(temporary) / "extracted"
        extracted.mkdir()
        subprocess.run([seven_zip(), "x", "-y", str(archive_path), f"-o{extracted}"],
                       check=True, stdout=subprocess.DEVNULL)
        actual = {p.relative_to(extracted).as_posix(): p.read_bytes()
                  for p in extracted.rglob("*") if p.is_file()}
        if actual.keys() != files.keys():
            raise ValueError(f"Bundle file list mismatch: {sorted(actual.keys() ^ files.keys())}")
        for name, data in files.items():
            if actual[name] != data:
                raise ValueError(f"Stale bundle entry: {name}")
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
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Transfer error: {exc}\n")
    print(f"Verified {ARCHIVE} SHA-256 and {count} files against generated plugins and guide.")


if __name__ == "__main__":
    main()
