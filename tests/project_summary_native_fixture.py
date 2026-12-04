"""Run the count helper with all application events replaced by local synthetic reads."""
import json
import os
from pathlib import Path
import subprocess


def native_summary(rows, *, changed='', remaining=500, active_matches=1, wrong_class=False, parent='project-a'):
    source = Path('src/things3_everywhere/workspace.applescript').read_text()
    task_guard = source[source.index('on taskCandidate('):source.index('end taskCandidate') + len('end taskCandidate')]
    helper = source[source.index('on projectCountRows('):source.index('end projectCountRows') + len('end projectCountRows')]
    helper = helper.replace('tell application id "com.culturedcode.ThingsMac"',
                            'using terms from application id "com.culturedcode.ThingsMac"').replace('end tell', 'end using terms from')
    substitutions = {
        'a reference to to dos of container': '0', 'count of children': 'rowCount',
        'id of children': 'my column(1)', 'status of children': 'my column(2)',
        'id of project of children': 'my column(3)', 'class of children': 'my column(4)',
        'modification date of children': 'my column(5)',
        'exists project id itemID': 'item activeReference of wrapperFlags',
        'class of activeReference': 'my nativeClass(activeReference)',
    }
    for old, new in substitutions.items():
        helper = helper.replace(old, new)
    assert 'tell application' not in helper and 'notes of' not in helper
    program = '''use framework "Foundation"
use scripting additions
property fixtureColumns : missing value
property wrapperFlags : {}
property activeFlags : {}
property rowCount : 0
property changedColumn : 0
property reads : {0, 0, 0, 0, 0}
property matchCount : 1
property wrongClass : false
property fixtureIndices : missing value
on column(n)
    set item n of reads to (item n of reads) + 1
    set values to (fixtureColumns's objectAtIndex:(n - 1)) as list
    if n is 3 then
        repeat with i from 1 to count of values
            if item i of values is "NULL" then set item i of values to missing value
        end repeat
    end if
    if n is changedColumn and item n of reads > 1 then set end of values to "changed"
    return values
end column
on activeTaskID(targetID)
    if matchCount > 1 then error number 7112
    set indexValue to fixtureIndices's objectForKey:targetID
    if indexValue is missing value then return missing value
    set i to indexValue as integer
    if not item i of activeFlags then return missing value
    return i
end activeTaskID
on nativeClass(ix)
    if wrongClass then return «class cobj»
    if item ix of wrapperFlags then return «class tspt»
    return «class tstk»
end nativeClass
'''
    program += task_guard + '\n' + helper + '''
on run
    set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
    set input to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
    set fixtureColumns to input's objectForKey:"columns"
    set rowCount to ((fixtureColumns's objectAtIndex:0)'s |count|()) as integer
    set fixtureIndices to input's objectForKey:"indices"
    set wrapperFlags to (input's objectForKey:"wrappers") as list
    set activeFlags to (input's objectForKey:"active") as list
    set changedColumn to (input's objectForKey:"changed") as integer
    set matchCount to (input's objectForKey:"active_matches") as integer
    set wrongClass to (input's objectForKey:"wrong_class") as boolean
    set response to current application's NSMutableDictionary's dictionary()
    try
        set evidence to my projectCountRows(0, (input's objectForKey:"parent") as text, (input's objectForKey:"remaining") as integer)
        response's setObject:evidence forKey:"evidence"
        response's setObject:true forKey:"ok"
    on error number n
        response's setObject:false forKey:"ok"
        response's setObject:n forKey:"error_number"
    end try
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:response options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
'''
    changed = {'': 0, 'ids': 1, 'statuses': 2, 'parents': 3, 'classes': 4, 'dates': 5}[changed]
    # source columns: ID, status, parent, class marker, modification date, wrapper, active.
    payload = {'columns': [[r[i] for r in rows] for i in range(5)],
               'indices': {r[0]: i + 1 for i, r in enumerate(rows)},
               'wrappers': [r[5] for r in rows], 'active': [r[6] for r in rows],
               'changed': changed, 'remaining': remaining, 'active_matches': active_matches,
               'wrong_class': wrong_class, 'parent': parent}
    result = subprocess.run(['/usr/bin/osascript', '-e', program], input=json.dumps(payload).encode(),
                            capture_output=True, timeout=10, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def native_active_membership(ids, target='task-a'):
    source = Path('src/things3_everywhere/workspace.applescript').read_text()
    helper = source[source.index('on activeTaskID('):source.index('end activeTaskID') + len('end activeTaskID')]
    helper = helper.replace('tell application id "com.culturedcode.ThingsMac"',
                            'using terms from application id "com.culturedcode.ThingsMac"').replace('end tell', 'end using terms from')
    helper = helper.replace('set matches to a reference to (to dos whose id is targetID)', 'set matches to {1}')
    helper = helper.replace('set matchedIDs to id of matches', 'set matchedIDs to fixtureIDs')
    assert 'tell application' not in helper
    program = '''use framework "Foundation"
property fixtureIDs : {}
''' + helper + '''
on run
    set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
    set input to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
    set fixtureIDs to (input's objectForKey:"ids") as list
    try
        set found to my activeTaskID((input's objectForKey:"target") as text)
        if found is missing value then return "missing"
        return "verified"
    on error number n
        return n as text
    end try
end run
'''
    result = subprocess.run(['/usr/bin/osascript', '-e', program], input=json.dumps({'ids': ids, 'target': target}).encode(),
                            capture_output=True, timeout=10, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()
