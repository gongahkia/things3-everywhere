"""Read-only release checks. Source, synthetic and fresh-process evidence stay separate."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from declaration_manifest import manifest
from check_registration import inspect_registration
from things3_everywhere.bootstrap import REQUIRED_PACKAGES
from things3_everywhere.diagnostics import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]
CHECKERS = ('mcp', 'workspace', 'capabilities', 'projections', 'batch', 'sorting', 'lifecycle',
            'scheduling', 'scheduled_creation', 'batch_creation', 'project_creation',
            'area_creation', 'ui', 'tag_creation', 'tag_usage', 'everyday',
            'write_approval', 'approved_creation')


def run(command, timeout=300):
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                                env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        return result.returncode == 0, result.stdout + result.stderr
    except (OSError, subprocess.SubprocessError):
        return False, ''


async def runtime_manifest(command, args=()):
    # This launches a new standalone process, even when its command came from registration.
    # It never attaches to, restarts or identifies an existing client's server process.
    params = StdioServerParameters(command=command, args=list(args), cwd=str(ROOT),
        env={'THINGS_ALLOW_WRITES': 'false'})
    with anyio.fail_after(30), tempfile.TemporaryFile(mode='w+') as errors:
        async with stdio_client(params, errlog=errors) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
                first = (await session.call_tool('things_server_info', {})).structuredContent
                second = (await session.call_tool('things_server_info', {})).structuredContent
                if (first['instance_id'] != second['instance_id']
                        or any(info['writes_enabled'] is not False or info['approved_creation']['enabled'] is not False
                               for info in (first, second))):
                    raise ValueError('Runtime identity or policy differs')
                observed = manifest(listed.tools, first['capabilities']['operation_capabilities'], first['schema_version'])
    return observed, {'schema_version': first['schema_version'], 'instance_id': first['instance_id'],
        'stable_instance': True, 'writes_enabled': False, 'approved_creation_enabled': False,
        'tools': len(listed.tools),
        'operations': len(first['capabilities']['operation_capabilities']['operations']),
        'raw_annotations_observed': all(t.annotations is not None for t in listed.tools)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Public, task-free JSON verification summary.')
    parser.add_argument('--manifest', type=Path, help='Write deterministic public source declarations.')
    parser.add_argument('--registered-config', type=Path, help='Private codex mcp get --json fixture; launch only a validated local command.')
    args = parser.parse_args()
    results = []

    def record(name, evidence, passed=None, **details):
        status = 'SKIPPED' if passed is None else 'PASS' if passed else 'FAIL'
        results.append({'check': name, 'evidence': evidence, 'status': status, **details})
        print(f'{name}: {status}', file=sys.stderr, flush=True)

    source = manifest()
    pinned = (ROOT / '.python-version').read_text().strip()
    if args.manifest:
        args.manifest.write_text(json.dumps(source, indent=2, ensure_ascii=True) + '\n')
    record('runtime_requirements', 'source_only', (3, 11) <= sys.version_info[:2] < (4, 0),
           python=platform.python_version(), platform=sys.platform, architecture=platform.machine(),
           production_platform='darwin_required', pinned_runtime=pinned)
    record('dependency_versions', 'source_only', all(importlib.metadata.version(k) == v for k, v in REQUIRED_PACKAGES))
    record('inventory', 'source_only', len(source['tools']) == 23 and
           len(source['operation_capabilities']['operations']) == 63 and source['schema_version'] == SCHEMA_VERSION,
           schema=source['schema_version'], tools=len(source['tools']),
           operations=len(source['operation_capabilities']['operations']), hashes=source['hashes'])
    commands = [
        ('frozen_environment', 'source_only', ['uv', 'sync', '--frozen', '--check', '--python', pinned]),
        ('python_compilation', 'source_only', [sys.executable, '-m', 'compileall', '-q', 'src', 'tests', 'scripts']),
        ('python_suite', 'synthetic', [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q']),
        *[(f'checker_{name}', 'synthetic', [sys.executable, f'scripts/check_{name}.py', '--fake']) for name in CHECKERS],
        ('documentation', 'source_only', [sys.executable, 'scripts/check_docs.py']),
        ('shell_syntax', 'source_only', ['sh', '-n', 'scripts/run_mcp.sh']),
        ('diff_whitespace', 'source_only', ['git', 'diff', '--check']),
    ]
    for name, evidence, command in commands:
        passed, output = run(command, timeout=600 if name == 'python_suite' else 300)
        details = {}
        if name == 'python_suite':
            match = re.search(r'Ran (\d+) tests', output)
            details['tests'] = int(match[1]) if match else None
            details['failed'] = re.findall(r'^(?:FAIL|ERROR): ([A-Za-z0-9_]+)', output, re.MULTILINE)
            skipped = re.search(r'skipped=(\d+)', output)
            details['skipped'] = int(skipped[1]) if skipped else 0
        record(name, evidence, passed, **details)
    scripts = sorted([*ROOT.glob('src/**/*.applescript'), *ROOT.glob('scripts/*.applescript')])
    if sys.platform == 'darwin':
        with tempfile.TemporaryDirectory() as folder:
            outcomes = [run(['/usr/bin/osacompile', '-o', str(Path(folder) / f'{i}.scpt'), str(script)])[0]
                        for i, script in enumerate(scripts)]
        record('applescript_compilation', 'source_only', all(outcomes), files=len(scripts),
               failed=[str(p.relative_to(ROOT)) for p, ok in zip(scripts, outcomes) if not ok], executed=False)
        passed, _ = run(['zsh', '-n', 'scripts/run_mcp.sh'])
        record('zsh_syntax', 'source_only', passed)
        passed, _ = run([sys.executable, 'scripts/setup.py'])
        record('setup_preflight', 'source_only', passed)
    else:
        record('applescript_compilation', 'source_only', reason='macOS and Things dictionary required')
        record('setup_preflight', 'source_only', reason='macOS required')
    for name, command, command_args in (
        ('fresh_launcher', str(ROOT / 'scripts/run_mcp.sh'), ()),
        ('fresh_console', str(ROOT / '.venv/bin/things3-everywhere-mcp'), ()),
    ):
        try:
            observed, details = anyio.run(runtime_manifest, command, command_args)
            record(name, 'fresh_standalone_runtime', observed == source, **details,
                   manifest_sha256=observed['hashes']['manifest'])
        except Exception:
            record(name, 'fresh_standalone_runtime', False, error_code='RUNTIME_CHECK_FAILED')
    if args.registered_config:
        try:
            config = json.loads(args.registered_config.read_text())
            assessment = inspect_registration(config)
            record('persistent_registration_policy', 'source_only', assessment['status'] == 'PASS', **{
                k: v for k, v in assessment.items() if k != 'status'})
            if assessment['status'] == 'PASS':
                observed, details = anyio.run(runtime_manifest, config['transport']['command'])
                record('fresh_registered_command', 'fresh_standalone_runtime', observed == source, **details,
                       manifest_sha256=observed['hashes']['manifest'], existing_client_process=False)
        except Exception:
            record('registration_fixture', 'source_only', False, error_code='REGISTRATION_CHECK_FAILED')
    else:
        record('persistent_registration_policy', 'source_only', reason='No explicit registration fixture supplied')
    record('active_registered_declarations', 'actual_registered_runtime', reason='Requires tools/list captured on the actual fresh client connection; see final acceptance prompt')
    record('live_reads', 'live_read_only', reason='Run explicit scoped registered acceptance separately; this workflow accesses no tasks')
    record('creation_receipts', 'historical_live_write_acceptance', reason='Preserved historical reports; no new creation performed')
    mandatory = [r for r in results if r['evidence'] in ('source_only', 'synthetic', 'fresh_standalone_runtime')
                 and r['check'] != 'persistent_registration_policy']
    summary = {'format_version': 1, 'tranche': '39', 'schema_version': source['schema_version'],
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS' if all(r['status'] == 'PASS' for r in mandatory) and
                  not any(r['status'] == 'FAIL' for r in results) else 'INCOMPLETE',
        'scope': 'source_and_synthetic_and_fresh_standalone_only_not_release_acceptance',
        'things_mutations': 0, 'ui_navigation': 0, 'registration_changes': 0, 'results': results}
    args.output.write_text(json.dumps(summary, indent=2) + '\n')
    return int(summary['status'] != 'PASS')


if __name__ == '__main__':
    sys.exit(main())
