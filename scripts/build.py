#!/usr/bin/env python3
"""Build plugins into plugins/<key>/ (python scripts/build.py --plugin frontend|backend|all)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from skillkit.cli import build_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(build_main())
