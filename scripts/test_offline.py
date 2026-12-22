"""Discover the checkout's offline unittest suite from any working directory."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

CHECKERS = ('mcp', 'workspace', 'capabilities', 'projections', 'batch', 'sorting', 'lifecycle',
            'scheduling', 'scheduled_creation', 'batch_creation', 'project_creation',
            'area_creation', 'ui', 'tag_creation', 'tag_usage', 'everyday',
            'write_approval', 'approved_creation')


def checker_commands():
    for name in CHECKERS:
        yield f'checker_{name}', [sys.executable, f'scripts/check_{name}.py', '--fake']


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    if sys.argv[1:] == ["--checkers"]:
        for name, command in checker_commands():
            print(name, flush=True)
            subprocess.run(command, check=True, env={**os.environ, "THINGS_ALLOW_WRITES": "false"})
        sys.exit(0)
    unittest.main(module=None, argv=[sys.argv[0], "discover", "-s", "tests", *sys.argv[1:]])
