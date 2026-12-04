"""Discover the checkout's offline unittest suite from any working directory."""

import os
from pathlib import Path
import sys
import unittest


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    unittest.main(module=None, argv=[sys.argv[0], "discover", "-s", "tests", *sys.argv[1:]])
