"""Opt-in bounded, notes-free project measurements; emits no task IDs or content.

Cold means a fresh Python/MCP service, not an app restart or cleared OS caches.
Every native measurement uses a new osascript process. No registration changes.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
from time import perf_counter
from threading import local

from things3_everywhere.runtime import live_service
from things3_everywhere.server import tool_result
from things3_everywhere.tools import dispatch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'src/things3_everywhere/workspace.applescript'


def measured_service():
    service = live_service(read_only=True)
    state = local()
    service._measurements = state
    transport = service.adapter.transport
    native_run = transport.run

    def run(command, **kwargs):
        key = 'dictionary_seconds' if command[0] == '/usr/bin/sdef' else 'native_process_seconds'
        with timer(state.metrics, key):
            return native_run(command, **kwargs)

    class MeasuredLock:
        def __init__(self, lock):
            self.lock = lock

        def __enter__(self):
            with timer(state.metrics, 'lock_wait_seconds'):
                self.lock.acquire()

        def __exit__(self, *args):
            self.lock.release()

    transport.run = run
    service.workspace._lock = MeasuredLock(service.workspace._lock)
    return service


@contextmanager
def timer(result, key):
    start = perf_counter()
    try:
        yield
    finally:
        result[key] = result.get(key, 0) + perf_counter() - start


def instrument(source, *, summary=False):
    helpers = '''
property timings : missing value
on tick()
    return current application's NSDate's timeIntervalSinceReferenceDate() as real
end tick
on recordTime(label, started)
    set elapsed to my tick() - started
    set previous to timings's objectForKey:label
    if previous is missing value then set previous to 0
    timings's setObject:((previous as real) + elapsed) forKey:label
end recordTime
'''
    source = source.replace('on run\n', helpers + '\non run\n    set timings to current application\'s NSMutableDictionary\'s dictionary()\n')
    for handler, label in [('scopedContainer(scope)', 'scope_identity'), ('activeTask(t)', 'active_membership'),
                           ('activeTaskID(targetID)', 'count_active_membership' if summary else 'active_membership'),
                           ('projectCountRows(container, targetID, remainingCandidates)', 'count_projection'),
                           ('summaryRow(t)', 'task_properties')]:
        name = handler.split('(')[0]
        source = source.replace('on ' + handler + '\n', 'on ' + handler + '\n    set measuredStart to my tick()\n')
        if name in ('activeTask', 'activeTaskID'):
            variable = 'matchedIDs' if name == 'activeTaskID' else 'matches'
            source = source.replace('if (count of ' + variable + ') is 0 then return missing value',
                'if (count of ' + variable + ') is 0 then\n                my recordTime("' + label + '", measuredStart)\n                return missing value\n            end if', 1)
        target = {'scopedContainer': 'return container', 'activeTask': 'return activeReference',
                  'activeTaskID': 'return a reference to item 1 of matches', 'projectCountRows': 'return evidence',
                  'summaryRow': 'return {itemID, itemTitle, itemStatus, itemTags, deadline, projectID, areaID, stamp}'}[name]
        start = source.index('on ' + handler + '\n')
        end = source.index('end ' + name, start)
        source = source[:start] + source[start:end].replace(target, 'my recordTime("' + label + '", measuredStart)\n        ' + target) + source[end:]
    selection = 'set scopeCandidates to my taskReferences(scopeContainer, history, logbookProject)'
    source = source.replace(selection, 'set enumerationStart to my tick()\n                    ' + selection)
    counted = 'if candidateCount > 500 then error number 7111'
    source = source.replace(counted, counted + '\n                        my recordTime("task_enumeration", enumerationStart)')
    bulk = 'else if operation is "workspace_tasks" then\n'
    end_bulk = '                else\n                    repeat with candidate in candidates'
    if source.count(bulk) != 1 or source.count(end_bulk) != 1:
        raise ValueError('Workspace projection markers changed.')
    source = source.replace(bulk, bulk + '                    set bulkStart to my tick()\n')
    source = source.replace(end_bulk, '                    my recordTime("bulk_properties", bulkStart)\n' + end_bulk)
    source = source.replace('response\'s setObject:rows forKey:"rows"',
        'response\'s setObject:timings forKey:"timings"\n        response\'s setObject:rows forKey:"rows"')
    return source


def native_profile(projects, *, summary=False):
    observations = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'profile.applescript'
        path.write_text(instrument(SCRIPT.read_text(), summary=summary))
        requests = [{'operation': 'workspace_collections', 'kind': 'project', 'include_open_counts': True}] if summary else [
            {'operation': 'workspace_tasks', 'scope': {'kind': 'project', 'id': p['id']}} for p in projects]
        for request in requests:
            start = perf_counter()
            result = subprocess.run(['/usr/bin/osascript', str(path)], input=json.dumps(request).encode(),
                capture_output=True, timeout=20, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
            wall = perf_counter() - start
            body = json.loads(result.stdout) if result.returncode == 0 else {}
            if body.get('ok') is not True:
                raise RuntimeError('Read-only native profiling failed; details suppressed')
            observations.append({'candidate_tasks': sum(len(g[1]) for g in body['project_tasks']) if summary else len(body['rows']), 'wall_seconds': wall,
                                 'phases_seconds': body['timings']})
    return observations


def measured_summary(service, *, expected_projects=None):
    service._measurements.metrics = {}
    start = perf_counter()
    body, failed = dispatch(service, 'things_list_collections', {
        'kind': 'project', 'include_open_counts': True, 'page_size': 100})
    wall = perf_counter() - start
    if failed or body['has_more'] or not body['open_counts']['complete']:
        raise RuntimeError('Read-only project summary failed; details suppressed')
    projects = [(p['id'], p['open_task_count']) for p in body['collections']]
    if expected_projects is not None and projects != expected_projects:
        raise RuntimeError('Project comparison rejected because identities or counts changed.')
    start = perf_counter()
    encoded = tool_result(body, False).model_dump_json(by_alias=True, exclude_none=True).encode()
    return {'wall_seconds': wall, 'open_counts': [count for _, count in projects],
            'result_bytes': len(encoded), 'serialization_seconds': perf_counter() - start,
            'layers_seconds': dict(service._measurements.metrics)}


async def wire_profile(repeats):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    # correlated same-call server durations go to a temporary task-free file, never stdout.
    program = '''
import json, sys
from pathlib import Path
from time import perf_counter
sys.path.insert(0, 'scripts')
from benchmark_projects import measured_service
from things3_everywhere import server
service = measured_service()
original = server.dispatch
def measured_dispatch(*args):
    service._measurements.metrics = {}
    start = perf_counter()
    result = original(*args)
    observation = {'dispatch_seconds': perf_counter() - start,
                   'layers_seconds': dict(service._measurements.metrics)}
    with Path(sys.argv[1]).open('a') as stream:
        stream.write(json.dumps(observation) + '\\n')
    return result
server.dispatch = measured_dispatch
server.configure_logging()
server.anyio.run(server.serve, service)
'''
    entries = []
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / 'timings.jsonl'
        params = StdioServerParameters(command=sys.executable, args=['-c', program, str(trace)],
                                      cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false', 'THINGS_TOOLSET': 'detailed'})
        started = perf_counter()
        with open(os.devnull, 'w') as errors:
            async with stdio_client(params, errlog=errors) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    initialization = perf_counter() - started
                    for _ in range(repeats):
                        start = perf_counter()
                        result = await session.call_tool('things_list_collections', {
                            'kind': 'project', 'include_open_counts': True, 'page_size': 100})
                        wall = perf_counter() - start
                        if result.isError or result.structuredContent['has_more']:
                            raise RuntimeError('Wire benchmark failed; details suppressed')
                        observation = json.loads(trace.read_text().splitlines()[-1])
                        observation.update(client_seconds=wall,
                            protocol_response_client_residual_seconds=wall - observation['dispatch_seconds'],
                            result_bytes=len(result.model_dump_json(by_alias=True, exclude_none=True).encode()),
                            open_total=sum(p['open_task_count'] for p in result.structuredContent['collections']))
                        entries.append(observation)
    return {'initialization_seconds': initialization, 'calls': entries,
            'notes_accessed': False, 'mutations': 0, 'ui_actions': 0,
            'evidence': 'fresh_instrumented_stdio_not_registered',
            'residual_includes': 'worker_scheduling_result_construction_temporary_trace_write_protocol_and_client_processing'}


def measured_query(service, project):
    service._measurements.metrics = {}
    start = perf_counter()
    body, failed = dispatch(service, 'things_query_tasks', {
        'scope': {'kind': 'project', 'id': project['id']}, 'filters': {'status': 'open'},
        'page_size': 1, 'include_notes': False})
    if failed:
        raise RuntimeError('Read-only project query failed; details suppressed')
    query_wall = perf_counter() - start
    layers = dict(service._measurements.metrics)
    # matched_count covers the entire scope. No continuation is needed for this measurement.
    if body['next_cursor']:
        service.workspace.discard_cursor(body['next_cursor'])
    start = perf_counter()
    encoded = tool_result(body, False).model_dump_json(by_alias=True, exclude_none=True).encode()
    return {'open_count': body['matched_count'], 'scanned_count': body['scanned_count'],
            'wall_seconds': query_wall, 'serialization_seconds': perf_counter() - start,
            'result_bytes': len(encoded), 'layers_seconds': layers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-read-only', action='store_true', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, choices=(1, 2, 3), default=2)
    parser.add_argument('--profile', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--summary-only', action='store_true')
    mode.add_argument('--wire-only', action='store_true')
    mode.add_argument('--compare', action='store_true', help='Compare discovery plus concurrent scoped queries with one count discovery on the same source.')
    args = parser.parse_args()
    if args.wire_only:
        import anyio
        report = anyio.run(wire_profile, args.repeats)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report), flush=True)
        return 0
    report = {'notes_accessed': False, 'mutations': 0, 'ui_actions': 0, 'runs': []}
    projects = []
    for repeat in range(args.repeats):
        run = {'temperature': 'fresh_service' if repeat == 0 else 'warm_app_fresh_service'}
        for mode in (() if args.summary_only else ('concurrent',) if args.compare else ('sequential', 'concurrent')):
            service = measured_service()
            service._measurements.metrics = {}
            with timer(run, mode + '_seconds'):
                discovery_started = perf_counter()
                discovered = service.list_collections('project', page_size=100)
                if discovered['has_more']:
                    raise RuntimeError('Benchmark requires at most 100 discovered projects')
                projects = discovered['collections']
                run[mode + '_discovery_seconds'] = perf_counter() - discovery_started
                if mode == 'sequential':
                    entries = [measured_query(service, p) for p in projects]
                else:
                    with ThreadPoolExecutor(max_workers=min(7, max(1, len(projects)))) as pool:
                        entries = list(pool.map(lambda p: measured_query(service, p), projects))
            run[mode] = entries
        if args.profile:
            run['native_profile'] = native_profile(projects, summary=args.summary_only)
        if args.summary_only or args.compare:
            expected = None
            if args.compare:
                expected = [(p['id'], r['open_count']) for p, r in zip(projects, run['concurrent'], strict=True)]
            run['summary'] = measured_summary(measured_service(), expected_projects=expected)
        report['runs'].append(run)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({'run': repeat, **{k: v for k, v in run.items() if k.endswith('_seconds') or k == 'summary'}}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
