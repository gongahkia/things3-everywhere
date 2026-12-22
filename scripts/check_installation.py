"""Install a local sdist and wheel into new temporary environments; no registration or task reads."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdist', type=Path, required=True)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = {'evidence': 'isolated_clean_install', 'status': 'FAIL', 'things_mutations': 0,
              'task_reads': 0, 'registration_changes': 0, 'checks': []}
    uv = shutil.which('uv')
    if sys.platform != 'darwin' or not uv:
        result['error_code'] = 'MACOS_AND_UV_REQUIRED'
        args.output.write_text(json.dumps(result, indent=2) + '\n')
        return 1
    # dependencies and uv cache are new; the pinned interpreter may already exist on the host.
    with tempfile.TemporaryDirectory(prefix='things35-install-') as temporary:
        folder = Path(temporary)
        checkout = folder / 'Checkout with spaces 雪'
        checkout.mkdir()
        env = {'HOME': os.environ['HOME'], 'PATH': f'{Path(uv).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',
               'THINGS_ALLOW_WRITES': 'false', 'UV_CACHE_DIR': str(folder / 'empty-cache')}

        def check(name, command):
            process = subprocess.run(command, cwd=checkout, env=env, capture_output=True, timeout=300)
            result['checks'].append({'check': name, 'status': 'PASS' if process.returncode == 0 else 'FAIL'})
            if process.returncode:
                raise RuntimeError(name)
            return process.stdout

        try:
            with tarfile.open(args.sdist) as archive:
                members = archive.getmembers()
                if any(m.issym() or m.islnk() or m.name.startswith('/') or '..' in Path(m.name).parts for m in members):
                    raise RuntimeError('UNSAFE_ARCHIVE')
                archive.extractall(checkout, filter='data')
            roots = list(checkout.iterdir())
            if len(roots) != 1 or not roots[0].is_dir():
                raise RuntimeError('SDIST_LAYOUT')
            checkout = roots[0]
            if (checkout / '.venv').exists():
                raise RuntimeError('NONEMPTY_ENVIRONMENT')
            check('setup_preflight', ['/usr/bin/env', 'python3', 'scripts/setup.py'])
            check('setup_apply', ['/usr/bin/env', 'python3', 'scripts/setup.py', '--apply'])
            check('setup_repeat', ['/usr/bin/env', 'python3', 'scripts/setup.py', '--apply'])
            pinned = (checkout / '.python-version').read_text().strip()
            check('locked_environment', [uv, 'sync', '--frozen', '--check', '--python', pinned])
            python = str(checkout / '.venv/bin/python')
            check('bootstrap_clean_shell_eof', [str(checkout / 'scripts/run_mcp.sh')])
            expected_manifest = json.loads(check('sdist_manifest', [python, 'scripts/declaration_manifest.py']))
            requirements = check('locked_requirements', [uv, 'export', '--frozen', '--no-emit-project', '--format', 'requirements-txt'])
            req = folder / 'requirements.txt'
            req.write_bytes(requirements)
            wheel_env = folder / 'wheel environment 雪'
            check('wheel_venv', [uv, 'venv', '--python', pinned, str(wheel_env)])
            wheel_python = str(wheel_env / 'bin/python')
            check('wheel_locked_dependencies', [uv, 'pip', 'install', '--python', wheel_python, '--require-hashes', '-r', str(req)])
            check('wheel_install', [uv, 'pip', 'install', '--python', wheel_python, '--no-deps', str(args.wheel.resolve())])
            wheel_manifest = json.loads(check('wheel_manifest', [wheel_python, 'scripts/declaration_manifest.py']))
            if wheel_manifest != expected_manifest:
                raise RuntimeError('WHEEL_DECLARATION_MISMATCH')
            check('wheel_health', [str(wheel_env / 'bin/things3-everywhere'), 'health'])
            check('wheel_entrypoint_eof', [str(wheel_env / 'bin/things3-everywhere-mcp')])
            with zipfile.ZipFile(args.wheel) as archive:
                names = archive.namelist()
                native = [n for n in names if n.endswith('.applescript')]
                if len(native) != 6 or any(n.startswith(('.local/', 'private/', 'tests/', 'scripts/')) for n in names):
                    raise RuntimeError('WHEEL_RESOURCES_OR_PRIVACY')
            result.update(status='PASS', empty_dependency_cache=True, existing_pinned_interpreter_allowed=True,
                          spaces_unicode_path=True, repeated_setup=True, wheel_native_scripts=len(native),
                          manifest_sha256=wheel_manifest['hashes']['manifest'], clean_machine_acceptance=False,
                          artifacts={p.name: sha256(p.read_bytes()).hexdigest() for p in (args.sdist, args.wheel)})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile):
            result['error_code'] = 'INSTALLATION_CHECK_FAILED'
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    return int(result['status'] != 'PASS')


if __name__ == '__main__':
    sys.exit(main())
