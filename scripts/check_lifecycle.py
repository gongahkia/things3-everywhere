"""Opt-in, read-only lifecycle acceptance through a fresh SDK MCP; aggregate output only."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require, CheckFailed
from things3_everywhere.diagnostics import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]
LOGBOOK = {'kind': 'builtin', 'id': 'Logbook'}


def independent_control():
    # intentionally independent of the bridge's date formatter and query projection.
    script = '''use framework "Foundation"
use scripting additions
on observed(t, dateKind)
    tell application id "com.culturedcode.ThingsMac"
        set taskID to id of t
        if (class of t is not to do and class of t is not selected to do) or (exists project id taskID) then error number 7104
        if dateKind is "completed" then
            set d to completion date of t
        else
            set d to cancellation date of t
        end if
        if d is missing value then error number 7119
        return {taskID, year of d as integer, month of d as integer, day of d as integer, time of d}
    end tell
end observed
on run
    tell application id "com.culturedcode.ThingsMac"
        set lb to list "Logbook"
        set completedCount to count of (to dos of lb whose status is completed)
        if completedCount is 0 then error number 7119
        set c to first to do of lb whose status is completed
        set completedControl to my observed(c, "completed")
        set propertiesEqual to (completion date of c is cancellation date of c)
        set canceledCount to count of (to dos of lb whose status is canceled)
        set canceledControl to current application's NSNull's |null|()
        if canceledCount > 0 then set canceledControl to my observed(first to do of lb whose status is canceled, "canceled")
        set totalCount to count of to dos of lb
        set activeCompletedCount to count of (to dos whose status is completed)
    end tell
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:{completedControl, canceledControl, totalCount, activeCompletedCount, propertiesEqual} options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
'''
    try:
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise ValueError()
        return json.loads(result.stdout)
    except (ValueError, OSError, subprocess.SubprocessError):
        raise CheckFailed('CONTROL_UNAVAILABLE') from None


async def window_check(session, control, status):
    id, yy, mm, dd, seconds = control
    start = date(yy, mm, dd)
    end = start + timedelta(days=1)
    filters = {'status': status, status + '_from': start.isoformat(), status + '_before': end.isoformat()}
    args = {'scope': LOGBOOK, 'filters': filters, 'page_size': 2}
    p = await call(session, 'things_query_tasks', args)
    first = p
    ids = []
    pages = 0
    while True:
        require(p['scan_cap'] == 500 and p['scanned_count'] <= 500 and p['truncated'] is False)
        require(p['history']['coverage'] == 'logbook_only' and p['history']['native_date_window'])
        require(p['notes_state'] == 'not_requested')
        require(p['ordering'] == 'stable_id_ascending' and p['consistency'] == 'bounded_rescan_non_atomic')
        field = 'completion_date' if status == 'completed' else 'cancellation_date'
        require(all(r['status'] == status and r[field] == start.isoformat() and 'notes' not in r for r in p['tasks']))
        ids.extend(r['id'] for r in p['tasks'])
        pages += 1
        require(pages <= 250)
        if not p['has_more']:
            break
        p = await call(session, 'things_query_tasks', {**args, 'cursor': p['next_cursor']})
    require(id in ids and len(ids) == len(set(ids)) == first['matched_count'] and ids == sorted(ids))
    adjacent_args = {**args, 'filters': {
        'status': status, status + '_from': end.isoformat(), status + '_before': (end + timedelta(days=1)).isoformat()}}
    adjacent = await call(session, 'things_query_tasks', adjacent_args)
    adjacent_count = adjacent['matched_count']
    adjacent_ids = []
    adjacent_pages = 0
    while True:
        require(adjacent['history']['native_date_window'] and not adjacent['truncated'])
        require(adjacent['scanned_count'] <= 500)
        require(all(r['id'] != id and r['status'] == status and r[field] == end.isoformat()
                    and 'notes' not in r for r in adjacent['tasks']))
        adjacent_ids.extend(r['id'] for r in adjacent['tasks'])
        adjacent_pages += 1
        require(adjacent_pages <= 250)
        if not adjacent['has_more']:
            break
        adjacent = await call(session, 'things_query_tasks', {**adjacent_args, 'cursor': adjacent['next_cursor']})
    require(len(adjacent_ids) == len(set(adjacent_ids)) == adjacent_count)
    return {'status': 'PASS', 'scanned': first['scanned_count'], 'matched': first['matched_count'],
            'pages': pages, 'adjacent_exclusion': 'PASS', 'notes_omitted': True,
            'adjacent_matched': adjacent_count, 'time_of_day_observed': seconds != 0}


async def run(fake):
    report = {'source': 'synthetic' if fake else 'fresh_production_mcp', 'status': 'FAIL',
              'writes_enabled': False, 'checks': {}}
    try:
        control = ([['history-0000', 2032, 3, 14, 45296], ['history-0003', 2032, 3, 14, 45296], 4, 0, True] if fake else independent_control())
        args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
        env = {'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'}
        if os.environ.get('THINGS_APP_PATH'):
            env['THINGS_APP_PATH'] = os.environ['THINGS_APP_PATH']
        with anyio.fail_after(180), open(os.devnull, 'w') as private_stderr:
            params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT), env=env)
            async with stdio_client(params, errlog=private_stderr) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    info = await call(session, 'things_server_info', {'compact': True})
                    again = await call(session, 'things_server_info', {'compact': True})
                    require(info['schema_version'] == SCHEMA_VERSION and info['writes_enabled'] is False)
                    require(info['instance_id'] == again['instance_id'])
                    require(len((await session.list_tools()).tools) == 35)
                    report['schema_version'] = info['schema_version']
                    report['checks']['completion'] = await window_check(session, control[0], 'completed')
                    report['checks']['cancellation'] = (await window_check(session, control[1], 'canceled') if control[1] else
                        {'status': 'INCOMPLETE', 'reason': 'No existing canceled control.'})
                    canceled = await call(session, 'things_query_tasks', {'scope': LOGBOOK, 'filters': {
                        'status': 'canceled', 'canceled_from': date(*control[0][1:4]).isoformat(),
                        'canceled_before': (date(*control[0][1:4]) + timedelta(days=1)).isoformat()}})
                    require(all(r['status'] == 'canceled' and 'completion_date' not in r for r in canceled['tasks']))
                    report['checks']['logbook_candidates'] = control[2]
                    report['checks']['unlogged_completed_observed'] = control[3]
                    report['checks']['completed_properties_equal'] = control[4]
                    report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except TimeoutError:
        report['error_code'] = 'TIMEOUT'
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fake', action='store_true')
    mode.add_argument('--live', action='store_true')
    arguments = parser.parse_args()
    raise SystemExit(anyio.run(run, arguments.fake))
