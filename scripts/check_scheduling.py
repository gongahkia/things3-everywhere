"""Counts-only activation projection checks; live mode is read-only source SDK evidence."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys

import anyio
from mcp import StdioServerParameters

from check_mcp import call, require, CheckFailed, sampling_session
from things3_everywhere.diagnostics import SCHEMA_VERSION
from things3_everywhere.tools import TOOL_DEFINITIONS
from things3_everywhere.validation import task_id

ROOT = Path(__file__).resolve().parents[1]


def independent(id):
    """Read the documented property directly, separately from production scripts."""
    task_id(id)
    script = '''use framework "Foundation"
use scripting additions
set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
set targetID to (request's objectForKey:"id") as text
on observedDate(d)
    if d is missing value then return current application's NSNull's |null|()
    set fmt to current application's NSDateFormatter's alloc()'s init()
    fmt's setLocale:(current application's NSLocale's localeWithLocaleIdentifier:"en_US_POSIX")
    fmt's setTimeZone:(current application's NSTimeZone's localTimeZone())
    fmt's setDateFormat:"yyyy-MM-dd'T'HH:mm:ssxxx"
    return (fmt's stringFromDate:d) as text
end observedDate
set observation to current application's NSMutableDictionary's dictionary()
tell application id "com.culturedcode.ThingsMac"
    if not running then error number -600
    with timeout of 15 seconds
        if (exists project id targetID) or (exists area id targetID) then error number 7104
        set t to to do id targetID
        if class of t is not to do and class of t is not selected to do then error number 7104
        considering case
            if id of t is not targetID then error number 7105
        end considering
        observation's setObject:(id of t) forKey:"id"
        observation's setObject:(my observedDate(activation date of t)) forKey:"activation_date"
        observation's setObject:(my observedDate(due date of t)) forKey:"deadline"
        observation's setObject:(status of t as text) forKey:"status"
        observation's setObject:((count of (to dos of list "Today" whose id is targetID)) is 1) forKey:"today"
        observation's setObject:((count of (to dos of list "Upcoming" whose id is targetID)) is 1) forKey:"upcoming"
        observation's setObject:(frontmost) forKey:"frontmost"
    end timeout
end tell
set dataOut to current application's NSJSONSerialization's dataWithJSONObject:observation options:0 |error|:(missing value)
return (current application's NSString's alloc()'s initWithData:dataOut encoding:4) as text
'''
    # script on a temporary file keeps IDs out of argv and does not persist observations.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'observe.applescript'
        path.write_text(script)
        result = subprocess.run(['/usr/bin/osascript', str(path)], input=json.dumps({'id': id}),
                                text=True, capture_output=True, timeout=20)
    if result.returncode:
        raise CheckFailed('INDEPENDENT_READ_FAILED')
    return json.loads(result.stdout)


def completed_control():
    script = '''tell application id "com.culturedcode.ThingsMac"
    if not running then error number -600
    with timeout of 15 seconds
        set n to count of to dos of list "Logbook"
        if n > 5 then set n to 5
        if n is 0 then return ""
        repeat with t in (to dos 1 thru n of list "Logbook")
            if not (exists project id (id of t)) and (status of t is completed) then
                set observedCompletion to completion date of t
                if observedCompletion is not missing value then return {id of t, year of observedCompletion, month of observedCompletion as integer, day of observedCompletion}
            end if
        end repeat
    end timeout
    return ""
end tell'''
    result = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
    if result.returncode:
        raise CheckFailed('INDEPENDENT_READ_FAILED')
    if not result.stdout.strip():
        return None
    parts = result.stdout.strip().split(', ')
    require(len(parts) == 4)
    return task_id(parts[0]), date(*map(int, parts[1:]))


async def check_session(session, checks, *, fake, pages):
    await session.initialize()
    listed = (await session.list_tools()).tools
    require(len(listed) == 35)
    require({t.name: t.inputSchema for t in listed} == {t['name']: t['inputSchema'] for t in TOOL_DEFINITIONS})
    info = await call(session, 'things_server_info', {})
    again = await call(session, 'things_server_info', {'compact': True})
    require(info['schema_version'] == SCHEMA_VERSION)
    require(info['writes_enabled'] is info['approved_creation']['enabled'] is False)
    require(info['instance_id'] == again['instance_id'])
    checks['diagnostics'] = {'status': 'PASS', 'tools': 35, 'operations': len(info['capabilities']['operation_capabilities']['operations'])}
    controls = {}
    for scope in ('Today', 'Upcoming', 'Anytime', 'Someday'):
        args = {'scope': {'kind': 'builtin', 'id': scope}, 'page_size': 2}
        thin = await pages.read('things_query_tasks', args)
        observed = await pages.read('things_query_tasks', {**args, 'include_activation_date': True})
        require([r['id'] for r in thin['tasks']] == [r['id'] for r in observed['tasks']])
        require(thin['matched_count'] == observed['matched_count'] and observed['scanned_count'] <= 500)
        for before, after in zip(thin['tasks'], observed['tasks']):
            require('notes' not in after)
            require(before == {k: v for k, v in after.items() if k not in ('activation_date', 'activation_date_state')})
            controls[after['id']] = after
            if not fake:
                direct = independent(after['id'])
                require(direct['id'] == after['id'] and direct['activation_date'] == after['activation_date'])
                require(direct['status'] == after['status'])
                require((direct['deadline'][:10] if direct['deadline'] else None) == after['deadline'])
                if scope in ('Today', 'Upcoming'):
                    require(direct[scope.lower()] is True)
        checks[scope.lower()] = {'status': 'PASS' if observed['count'] else 'INCOMPLETE', 'count': observed['count'],
                                 'dated': sum(r['activation_date'] is not None for r in observed['tasks']),
                                 'missing': sum(r['activation_date'] is None for r in observed['tasks'])}
        if observed['next_cursor']:
            try:
                await pages.read('things_query_tasks', {**args, 'cursor': observed['next_cursor']})
            except CheckFailed as error:
                require(error.code == 'CURSOR_INCOMPATIBLE')
            else:
                raise CheckFailed()
            await pages.read('things_query_tasks', {**args, 'include_activation_date': True, 'cursor': observed['next_cursor']})
            checks['continuation'] = {'status': 'PASS', 'projection_binding': True}
    if not fake:
        control = completed_control()
        if control:
            id, center = control
            args = {'scope': {'kind': 'builtin', 'id': 'Logbook'}, 'page_size': 2, 'include_activation_date': True,
                    'filters': {'status': 'completed', 'completed_from': center.isoformat(),
                                'completed_before': (center + timedelta(days=1)).isoformat()}}
            page = await pages.read('things_query_tasks', args)
            for record in page['tasks']:
                direct = independent(record['id'])
                require(direct['activation_date'] == record['activation_date'] and direct['status'] == 'completed')
                controls[record['id']] = record
            checks['completed'] = {'status': 'PASS', 'count': page['count']}
        else:
            checks['completed'] = {'status': 'INCOMPLETE'}
    ids = list(controls)[:25]
    require(ids)
    batch = await call(session, 'things_get_tasks', {'ids': ids, 'include_activation_date': True, 'include_parent': True})
    require([r['id'] for r in batch['results']] == ids)
    for entry in batch['results']:
        id = entry['id']
        for parent in (False, True):
            args = {'id': id, 'include_notes': False, 'include_parent': parent}
            default = await call(session, 'things_get_task', args)
            projected = await call(session, 'things_get_task', {**args, 'include_activation_date': True})
            require(projected['task'] == entry['task'])
            require(default['task'] == {k: v for k, v in projected['task'].items()
                                        if k not in ('activation_date', 'activation_date_state')})
            require(projected['task']['activation_date'] == controls[id]['activation_date'])
            if parent:
                require(projected['parent_context'] == entry['parent_context'])
    checks['detail_batch_agreement'] = {'status': 'PASS', 'count': len(ids), 'notes_omitted': True, 'exact_ids': True}
    checks['semantic_controls'] = {'ui_when_equivalence': 'INCOMPLETE', 'day_rollover': 'INCOMPLETE',
                                   'known_repeating_instance': 'INCOMPLETE', 'activation_filtering': 'NOT_IMPLEMENTED'}
    final = await call(session, 'things_server_info', {'compact': True})
    require(final['writes_enabled'] is False and final['handoffs'] == info['handoffs'])


async def run(fake):
    report = {'source': 'synthetic' if fake else 'fresh_source_sdk_live_read_only', 'status': 'FAIL', 'checks': {}}
    args = [str(ROOT / 'tests/fake_server.py')] if fake else ['-m', 'things3_everywhere.server']
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT),
                                  env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed', 'TEST_ENABLE_FAKE_WRITES': 'false'})
    try:
        with anyio.fail_after(240), open(os.devnull, 'w') as private_stderr:
            async with sampling_session(params, private_stderr, report['checks']) as (session, pages):
                await check_session(session, report['checks'], fake=fake, pages=pages)
                report['status'] = 'PASS'
    except CheckFailed as error:
        report['error_code'] = error.code
    except Exception:
        report['error_code'] = 'CHECK_FAILED'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fake', action='store_true')
    mode.add_argument('--live', action='store_true')
    raise SystemExit(anyio.run(run, parser.parse_args().fake))
