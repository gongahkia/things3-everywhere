"""Canonical public declarations; no task content, startup disk hashes or registration edits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from mcp.types import Tool
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.safety import WritePolicy
from things3_everywhere.tools import TOOL_DEFINITIONS


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def declaration(tool):
    value = tool.model_dump(by_alias=True, exclude_none=True) if isinstance(tool, Tool) else Tool(**tool).model_dump(by_alias=True, exclude_none=True)
    return {key: value[key] for key in ('name', 'description', 'inputSchema', 'annotations') if key in value}


def manifest(tools=None, capabilities=None, schema=SCHEMA_VERSION):
    tools = sorted([declaration(tool) for tool in (TOOL_DEFINITIONS if tools is None else tools)], key=lambda t: t['name'])
    capabilities = operation_capabilities(WritePolicy(False)) if capabilities is None else capabilities
    if len({t['name'] for t in tools}) != len(tools):
        raise ValueError('Duplicate declarations')
    payload = {'schema_version': schema, 'tools': tools, 'operation_capabilities': capabilities}
    return {'format_version': 1, 'hash_algorithm': 'sha256_canonical_json_ascii_sorted_keys_compact',
            **payload, 'hashes': {'manifest': digest(payload), 'tools': digest(tools),
                'operation_capabilities': digest(capabilities),
                'per_tool': {t['name']: digest(t) for t in tools}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, help='Compare a previously captured current declaration manifest.')
    args = parser.parse_args()
    current = manifest()
    if args.compare:
        try:
            other = json.loads(args.compare.read_text())
            same = canonical(current) == canonical(other)
        except (OSError, ValueError):
            same = False
        print(json.dumps({'evidence': 'source_only', 'status': 'PASS' if same else 'FAIL',
                          'manifest_sha256': current['hashes']['manifest']}))
        return int(not same)
    print(json.dumps(current, indent=2, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
