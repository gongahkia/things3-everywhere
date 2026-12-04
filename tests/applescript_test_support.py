"""Test-only helpers for app-free excerpts and dictionary-dependent controls."""

from functools import cache
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from things3_everywhere.transport import BUNDLE_ID


requires_macos_applescript = unittest.skipUnless(
    sys.platform == "darwin", "Requires macOS AppleScript and Foundation"
)


@cache
def _dictionary_skip_reason():
    if sys.platform != "darwin":
        return "Requires macOS and the installed Things AppleScript dictionary"
    # Resolve the same bundle ID as the scripts, including apps outside /Applications.
    # Compile only. No Apple Event, task lookup or application command is executed.
    with tempfile.TemporaryDirectory() as directory:
        result = subprocess.run(
            [
                "/usr/bin/osacompile", "-o", str(Path(directory) / "dictionary.scpt"),
                "-e", f'using terms from application id "{BUNDLE_ID}"',
                "-e", "    return «class tstk»",
                "-e", "end using terms from",
            ],
            capture_output=True, text=True, timeout=10,
        )
    if result.returncode == 0:
        return None
    if BUNDLE_ID in result.stderr and "(-1728)" in result.stderr:
        return "Requires the installed Things AppleScript dictionary (bundle ID unavailable)"
    raise RuntimeError(f"Unexpected Things dictionary probe failure: {result.stderr.strip()}")


def requires_things_dictionary(test):
    reason = _dictionary_skip_reason()
    return unittest.skip(reason)(test) if reason is not None else test


def app_free_handlers(source, *names):
    """Extract only named, top-level handlers for compilation without Things."""
    handlers = []
    for name in names:
        matches = re.findall(
            rf"^on {re.escape(name)}\([^\n]*\)\n.*?^end {re.escape(name)}[ \t]*$",
            source,
            re.MULTILINE | re.DOTALL,
        )
        if len(matches) != 1:
            raise AssertionError(f"Expected one top-level AppleScript handler named {name}")
        if re.search(r'\bapplication\s+(?:id\s+)?["“]', matches[0], re.IGNORECASE):
            raise AssertionError(f"App-free handler {name} references an application dictionary")
        handlers.append(matches[0])
    return 'use framework "Foundation"\nuse scripting additions\n\n' + "\n\n".join(handlers) + "\n"
