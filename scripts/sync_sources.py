#!/usr/bin/env python3
"""Generate manifests, check local metadata, or compare pinned upstream sources."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from skillkit.cli import sources_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(sources_main())
