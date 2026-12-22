"""Temporary folders that are removed when the test ends, whether it passes or fails."""
from pathlib import Path
import tempfile


def temp_folder(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return Path(folder.name)
