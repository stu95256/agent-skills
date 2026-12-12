#!/usr/bin/env python3
"""Validate plugins and source records (python scripts/validate.py --plugin frontend|backend|all)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from skillkit.cli import validate_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(validate_main())
