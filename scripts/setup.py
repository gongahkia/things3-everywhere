"""Checkout-local installation; never register MCP or enable writes."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def installation_env():
    env = dict(os.environ)
    # inherited uv project selectors must not redirect this local installation.
    for key in ('VIRTUAL_ENV', 'UV_PROJECT', 'UV_WORKING_DIRECTORY', 'UV_NO_SYNC', 'UV_FROZEN', 'UV_LOCKED'):
        env.pop(key, None)
    env.update(THINGS_ALLOW_WRITES='false', UV_PROJECT_ENVIRONMENT=str(ROOT / '.venv'))
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Install locked dependencies into the checkout venv.')
    parser.add_argument('--live', action='store_true', help='Also read bounded live tasks without notes. Requires --apply.')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.exit(1, 'MACOS_REQUIRED: live deployment requires macOS.\n')
    if not (3, 11) <= sys.version_info[:2] < (4, 0):
        parser.exit(1, 'PYTHON_INCOMPATIBLE: run setup with Python >=3.11 and <4.\n')
    if not shutil.which('uv'):
        parser.exit(1, 'PREREQUISITE_MISSING: install uv, make it available on PATH, then rerun.\n')
    if any(not (ROOT / name).is_file() for name in (
            'pyproject.toml', 'uv.lock', '.python-version', 'scripts/run_mcp.sh',
            'src/things3_everywhere/bootstrap.py', 'src/things3_everywhere/things.applescript',
            'src/things3_everywhere/workspace.applescript', 'src/things3_everywhere/tag_creation.applescript',
            'src/things3_everywhere/area_creation.applescript')):
        parser.exit(1, 'CHECKOUT_INCOMPLETE: obtain the complete checkout including native scripts and lockfile.\n')
    if not os.access(ROOT / 'scripts/run_mcp.sh', os.X_OK):
        parser.exit(1, 'LAUNCHER_NOT_EXECUTABLE: restore executable permission on scripts/run_mcp.sh.\n')
    if (ROOT / '.venv').is_symlink():
        parser.exit(1, 'ENVIRONMENT_CONFLICT: .venv must be local, not a symbolic link. No changes applied.\n')
    if args.live and not args.apply:
        parser.error('--live requires --apply')
    if not args.apply:
        state = 'existing environment will be synchronized' if (ROOT / '.venv').exists() else 'new environment will be created'
        print('Preflight passed; ' + state + '. No changes applied. Use --apply for checkout-local frozen uv sync, '
              'task-free health and synthetic verification. --live adds task reads without notes. '
              'Registration remains a separate manual step; persistent writes stay disabled.')
        return 0
    pinned = (ROOT / '.python-version').read_text().strip()
    commands = [
        ['uv', 'sync', '--frozen', '--python', pinned],
        [str(ROOT / '.venv/bin/python'), '-m', 'things3_everywhere.cli', 'health', '--compact'],
        [str(ROOT / '.venv/bin/python'), str(ROOT / 'scripts/check_mcp.py'), '--fake'],
    ]
    if args.live:
        commands.append([str(ROOT / '.venv/bin/python'), str(ROOT / 'scripts/check_mcp.py'), '--live'])
    for stage, command in enumerate(commands, 1):
        try:
            # suppress raw dependency/runtime errors, which may embed private paths.
            result = subprocess.run(command, cwd=ROOT, env=installation_env(),
                                    capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            print(f'SETUP_FAILED: stage {stage} unavailable or timed out; no automatic retry.')
            return 1
        if result.returncode:
            recovery = ('Check network access, uv and the pinned Python runtime; the lockfile was not regenerated.'
                        if stage == 1 else 'Run .venv/bin/things3-everywhere health for sanitized installation diagnostics.'
                        if stage == 2 else 'Run scripts/check_mcp.py --fake with the checkout Python for synthetic diagnostics.'
                        if stage == 3 else 'Live reads failed; check Automation permission and Things availability.')
            print(f'SETUP_FAILED: stage {stage}. ' + recovery)
            return 1
    print('Setup verified. Registration is a separate manual step; see docs/operations.md.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
