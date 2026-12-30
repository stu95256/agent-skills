# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema==4.26.0"]
# ///
"""Run the implementation workflow from its repository CLI entry point."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
from implementation import main

if __name__ == "__main__":
    sys.exit(main())
