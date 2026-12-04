"""Inspect a Codex `mcp get --json` fixture without changing registration or launching it."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def inspect_registration(config, root=ROOT):
    if type(config) is not dict:
        return {'status': 'FAIL', 'issues': ['REGISTRATION_UNREADABLE'], 'changes_made': False}
    issues = []
    transport = config.get('transport', {}) if type(config) is dict else {}
    if type(transport) is not dict:
        transport = {}
    if config.get('name') != 'things3-everywhere' or config.get('enabled') is not True:
        issues.append('REGISTRATION_DISABLED_OR_DIFFERENT')
    if transport.get('type') != 'stdio':
        issues.append('STDIO_REQUIRED')
    command = transport.get('command')
    launcher = str(root / 'scripts/run_mcp.sh')
    legacy = str(root / '.venv/bin/things3-everywhere-mcp')
    if command not in (launcher, legacy) or transport.get('args', []) != []:
        issues.append('LAUNCHER_PATH_MISMATCH')
    env = transport.get('env') or {}
    if type(env) is not dict or env.get('THINGS_ALLOW_WRITES') != 'false':
        issues.append('EXPLICIT_DISABLED_WRITES_REQUIRED')
    # a verifier must not execute arbitrary extra environment configuration.
    if (type(env) is dict and set(env) - {'THINGS_ALLOW_WRITES'}) or transport.get('env_vars'):
        issues.append('ADDITIONAL_ENVIRONMENT_REQUIRES_REVIEW')
    if config.get('enabled_tools') is not None or config.get('disabled_tools') not in (None, []):
        issues.append('TOOL_SELECTION_REQUIRES_REVIEW')
    return {'status': 'FAIL' if issues else 'PASS', 'issues': issues,
            'launcher': 'wrapper' if command == launcher else 'legacy_console' if command == legacy else 'other',
            'changes_made': False, 'running_process_identity': 'not_observed'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path, help='Private output of codex mcp get things3-everywhere --json.')
    args = parser.parse_args()
    try:
        config = json.loads(args.fixture.read_text())
        if type(config) is not dict:
            raise ValueError()
        result = inspect_registration(config)
    except (OSError, ValueError, TypeError):
        result = {'status': 'FAIL', 'issues': ['REGISTRATION_UNREADABLE'], 'changes_made': False}
    print(json.dumps(result, indent=2))
    return int(result['status'] != 'PASS')


if __name__ == '__main__':
    sys.exit(main())
