"""Run all implementation checks. Require the real CLI tests and Linux container in acceptance mode."""
import os
import sys
import unittest
from pathlib import Path

if __name__ == "__main__":
    tests = Path(__file__).resolve().parent
    suite = unittest.defaultTestLoader.discover(str(tests), pattern="test_implementation*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    unexpected = [str(t) for t, _ in result.skipped
                  if not (os.name == "nt" and t._testMethodName == "test_real_package")]
    print(f"M4 {sys.platform}: {result.testsRun} tests, unexpected skips {unexpected}")
    sys.exit(int(not result.wasSuccessful() or bool(unexpected) or not result.testsRun))
