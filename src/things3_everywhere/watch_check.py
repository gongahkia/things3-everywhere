"""`watch --check`: every part the shared-folder route needs, tried once, with what to do about each fault.

Reads only. It never opens Things, shows a Touch ID window or names a task.
"""

import os
import subprocess

from . import link_token, local_approval
from .autostart import Autostart
from .errors import BridgeError
from .watch_log import Log, overloaded, watching

GOOD, WARN, BAD = 'good', 'wait', 'bad'
MARKS = {GOOD: 'ok     ', WARN: 'note   ', BAD: 'PROBLEM'}


def _folder(folder):
    from .folder_bridge import OWN_FILES, REQUEST, RESPONSE, check_folder
    path = check_folder(folder)
    running, auto = watching(path), Autostart()
    state = auto.status()['autostart']
    wakes = state == 'on' and auto.wakes(path)
    failing = state == 'failing'
    yield (GOOD, 'folder: private and suitable') if os.access(path, os.R_OK | os.W_OK) else (BAD, 'folder: cannot be read and written')
    yield (GOOD, 'watch: running') if running else (GOOD, 'watch: asleep; a request starts it') if wakes else (WARN, 'watch: not running, so the assistant gets no answers. Start it with: things3-everywhere watch FOLDER')
    if failing:
        yield BAD, f'automatic starting: the bridge failed the last time macOS started it. See {auto.errors}, then run: things3-everywhere autostart on FOLDER'
    elif state == 'broken':
        yield BAD, 'automatic starting: set up but not loaded by macOS. Run: things3-everywhere autostart on FOLDER'
    elif state == 'on' and not wakes:
        yield WARN, 'automatic starting: on, but for another folder'
    names = [name for name in os.listdir(path) if not name.startswith('.') and name not in OWN_FILES and not RESPONSE.fullmatch(name)]
    waiting = sum(bool(REQUEST.fullmatch(name)) for name in names)
    if waiting:
        yield WARN, f'requests: {waiting} waiting' + ('' if running or wakes else '; those under 15 minutes old will run when watch starts')
    if len(names) > waiting:
        yield WARN, f'files: {len(names) - waiting} not named request-NAME.json, so never answered'


def _things(service, run):
    info = service.server_info()
    things = info.get('things', {})
    if not things.get('detected'):
        yield BAD, f"Things: not found ({things.get('error_code')}). Install it, or set THINGS_APP_PATH"
        return
    yield ((GOOD, f"Things: build {things.get('build')}, reviewed for changes") if things.get('existing_task_build_reviewed') else
           (BAD, f"Things: build {things.get('build')} is not reviewed, so existing items cannot be changed. Run: things3-everywhere review-build --live"))
    try:
        with service._native().snapshot() as snapshot:
            snapshot.db.execute('SELECT 1 FROM main.TMTask LIMIT 1').fetchall()
        yield GOOD, "Things' data: readable"
    except BridgeError as error:
        yield BAD, f"Things' data: not readable ({error.code}). {error.message}"
    try:
        process = run(['/usr/bin/osascript', '-e', 'if application id "com.culturedcode.ThingsMac" is running then',
                       '-e', 'tell application id "com.culturedcode.ThingsMac" to count areas', '-e', 'else', '-e', 'return "closed"', '-e', 'end if'],
                      capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        yield BAD, 'Things app: did not answer in 15 seconds. Look for a macOS permission question, or restart Things'
        return
    if process.returncode:
        denied = '-1743' in process.stderr
        yield BAD, 'Things app: ' + ('macOS does not allow control of it. Allow it in System Settings, Privacy & Security, Automation' if denied
                                     else 'answered with an error. Restart Things')
    elif process.stdout.strip() == 'closed':
        yield WARN, 'Things app: closed. It opens by itself when needed, which makes the first request slower'
    else:
        yield GOOD, 'Things app: answers'


def _approval(service):
    state = local_approval.status()
    ready = state['helper_installed'] and state['key'] == 'ready'
    yield (GOOD, 'Touch ID approval: set up') if ready else (BAD, 'Touch ID approval: not set up. Run: things3-everywhere approval setup')
    if service.policy.startup_profile == 'read-only':
        yield WARN, 'changes: locked to read-only by THINGS_ALLOW_WRITES or THINGS_PERMISSION_PROFILE in this Terminal'
    if state.get('session') != 'none':
        yield WARN, 'timed session: active, so changes it covers run without a window. End it with: things3-everywhere session end'


def _load():
    if overloaded():
        yield WARN, overloaded()


def _token(_):
    yield (GOOD, 'Things token: saved') if link_token.saved() else (
        WARN, 'Things token: not saved, so This Evening, checklist edits, copies and reordering are refused. Run: things3-everywhere token set')


def check(folder, service, *, say, color=False, run=subprocess.run):
    """Returns (result, failed). One broken part never hides the others."""
    from .folder_bridge import _where
    log, counts = Log(say, color=color), {GOOD: 0, WARN: 0, BAD: 0}

    def part(name, results):
        try:
            for kind, text in results():
                counts[kind] += 1
                log.show(kind, f'{MARKS[kind]}  {text}')
        except BridgeError as error:
            counts[BAD] += 1
            log.show(BAD, f'{MARKS[BAD]}  {name}: {error.message} ({error.code})')
        except Exception as error:
            counts[BAD] += 1
            log.show(BAD, f'{MARKS[BAD]}  {name}: could not be checked ({_where(error)})')
    part('folder', lambda: _folder(folder))
    part('Things', lambda: _things(service(read_only=True), run))
    part('Touch ID approval', lambda: _approval(service(read_only=False)))
    part('load', _load)
    part('Things token', lambda: _token(None))
    return {'outcome': 'problems_found' if counts[BAD] else 'ready', 'ok': counts[GOOD], 'notes': counts[WARN], 'problems': counts[BAD]}, bool(counts[BAD])
