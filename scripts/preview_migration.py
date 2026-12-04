"""Read-only exact-ID migration planning. No notes, mutations or approval inputs."""

import argparse
import json
import os
from pathlib import Path

from things3_everywhere.errors import BridgeError, unexpected_error
from things3_everywhere.migration import preview
from things3_everywhere.runtime import live_service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-project-id', required=True)
    parser.add_argument('--destination-area-id')
    parser.add_argument('--output', type=Path, help='Create a new private JSON file; never overwrite.')
    args = parser.parse_args()
    try:
        result = preview(live_service(read_only=True).adapter,
                         args.source_project_id, args.destination_area_id)
        status = int(result['outcome'] == 'incomplete')
    except BridgeError as error:
        result, status = {'error': error.public()}, 1
    except Exception:
        result, status = {'error': unexpected_error().public()}, 1
    encoded = json.dumps(result, ensure_ascii=True, indent=2) + '\n'
    if args.output:
        try:
            with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
                stream.write(encoded)
        except OSError:
            print(json.dumps({'error': {'code': 'OUTPUT_UNAVAILABLE', 'message': 'Private output could not be created; existing files are never overwritten.'}}))
            return 1
        print(json.dumps({'outcome': result.get('outcome', 'error'), 'counts': result.get('counts'),
                          'mutated': False, 'private_output_written': True}))
    else:
        print(encoded, end='')
    return status


if __name__ == '__main__':
    raise SystemExit(main())
