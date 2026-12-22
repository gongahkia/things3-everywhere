"""Sanitized startup boundary; no dependency installation or task access."""
import importlib.metadata
import json
import os
from pathlib import Path
import sys

REQUIRED_PACKAGES = (('mcp', '1.30.0'), ('anyio', '4.16.0'), ('jsonschema', '4.26.0'),
                     ('cryptography', '50.0.2'))


def main():
    if not (3, 11) <= sys.version_info[:2] < (4, 0):
        code = 'PYTHON_INCOMPATIBLE'
    else:
        try:
            for package, expected in REQUIRED_PACKAGES:
                if importlib.metadata.version(package) != expected:
                    raise ImportError('Dependency version mismatch')
            from things3_everywhere import server
            expected_root = os.environ.get('THINGS_BRIDGE_CHECKOUT')
            if expected_root and Path(expected_root).resolve() != Path(server.__file__).resolve().parents[2]:
                raise ImportError('Checkout mismatch')
            serve = server.main
        except (ImportError, importlib.metadata.PackageNotFoundError):
            code = 'DEPENDENCIES_MISSING'
        except Exception:
            code = 'STARTUP_FAILED'
        else:
            serve()
            return
    sys.stderr.write(json.dumps({'error': {'code': code,
        'recovery': 'Run the checkout setup with the pinned runtime, then reconnect Codex.'}}) + '\n')
    raise SystemExit(1)


if __name__ == '__main__':
    main()
