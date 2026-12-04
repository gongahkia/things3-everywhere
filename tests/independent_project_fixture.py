"""Run the independent AppleScript with synthetic property reads, never Things events."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import tempfile


VERIFIER = Path('scripts/check_created_project_container.applescript')
FIELDS = {'title': 'Synthetic 雪 project', 'notes': 'Exact notes\n雪 🐢 & + ? #',
          'tags': ['Pending', '雪'], 'deadline': '2032-02-29'}
REQUEST = {'project_id': 'synthetic-project', 'fields': FIELDS}
OBSERVED = {'id': 'synthetic-project', 'class_code': 'tspt', 'match_count': 1,
            **FIELDS, 'status': 'open', 'area_id': None, 'child_count': 0}


FIXTURE_HANDLERS = '''
on fixtureValue(keyName)
    set failures to fixture's objectForKey:"failures"
    if failures is not missing value then
        set codeValue to failures's objectForKey:keyName
        if codeValue is not missing value then error number (codeValue as integer)
    end if
    set value to fixture's objectForKey:keyName
    if value is missing value then error number -1728
    return value
end fixtureValue

on fixtureProjects()
    set matches to my fixtureValue("match_count") as integer
    if matches < 0 or matches > 3 then error number 7200
    set candidates to {}
    repeat matches times
        set end of candidates to 1
    end repeat
    return candidates
end fixtureProjects

on fixtureClass()
    set codeValue to my fixtureValue("class_code") as text
    if codeValue is "tspt" then return «class tspt»
    if codeValue is "tstk" then return «class tstk»
    if codeValue is "tslt" then return «class tslt»
    return «class cobj»
end fixtureClass

on fixtureTags()
    return (my fixtureValue("tags")) as list
end fixtureTags

on fixtureDate()
    set value to my fixtureValue("deadline")
    if (value's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
    set dateValue to value as text
    set observedDate to current date
    set day of observedDate to 1
    set year of observedDate to (text 1 thru 4 of dateValue) as integer
    set month of observedDate to (text 6 thru 7 of dateValue) as integer
    set day of observedDate to (text 9 thru 10 of dateValue) as integer
    return observedDate
end fixtureDate

on fixtureStatus()
    set value to my fixtureValue("status") as text
    using terms from application id "com.culturedcode.ThingsMac"
        if value is "open" then return open
        if value is "completed" then return completed
        return canceled
    end using terms from
end fixtureStatus

on fixtureArea()
    set value to my fixtureValue("area_id")
    if (value's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
    return 1
end fixtureArea

on fixtureAreas()
    set candidates to {}
    repeat ((my fixtureValue("area_match_count")) as integer) times
        set end of candidates to 1
    end repeat
    return candidates
end fixtureAreas

on fixtureAreaClass()
    if ((my fixtureValue("area_class_code")) as text) is "tsaa" then return «class tsaa»
    return «class tspt»
end fixtureAreaClass

on fixtureAreaProjects()
    set values to my fixtureValue("area_projects")
    set candidates to {}
    set ix to 0
    repeat (values's |count|() as integer) times
        set end of candidates to ix
        set ix to ix + 1
    end repeat
    return candidates
end fixtureAreaProjects

on fixtureMember(ix)
    return (my fixtureValue("area_projects"))'s objectAtIndex:ix
end fixtureMember

on fixtureMemberClass(memberProject)
    set codeValue to (memberProject's objectForKey:"class_code") as text
    if codeValue is "tspt" then return «class tspt»
    return «class tstk»
end fixtureMemberClass

on fixtureMemberArea(memberProject)
    set parentValue to memberProject's objectForKey:"area_id"
    if parentValue is missing value then error number -1728
    if (parentValue's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
    return memberProject
end fixtureMemberArea

on fixtureMemberAreaClass(memberArea)
    if ((memberArea's objectForKey:"area_class_code") as text) is "tsaa" then return «class tsaa»
    return «class tspt»
end fixtureMemberAreaClass
'''


def synthetic_source():
    source = VERIFIER.read_text()
    replacements = {
        'set request to current application\'s NSJSONSerialization\'s JSONObjectWithData:raw options:0 |error|:(missing value)':
            'set envelope to current application\'s NSJSONSerialization\'s JSONObjectWithData:raw options:0 |error|:(missing value)\n'
            '        set request to envelope\'s objectForKey:"request"\n'
            '        set fixture to envelope\'s objectForKey:"observed"',
        'tell application id "com.culturedcode.ThingsMac"':
            'using terms from application id "com.culturedcode.ThingsMac"',
        'end tell': 'end using terms from',
        'projects whose id is projectID': 'my fixtureProjects()',
        'class of target': 'my fixtureClass()',
        'id of target': '(my fixtureValue("id")) as text',
        'name of target': '(my fixtureValue("title")) as text',
        'notes of target': '(my fixtureValue("notes")) as text',
        'name of tags of target': 'my fixtureTags()',
        'due date of target': 'my fixtureDate()',
        'status of target': 'my fixtureStatus()',
        'area of target': 'my fixtureArea()',
        'id of parentArea': '(my fixtureValue("area_id")) as text',
        'count of to dos of target': '(my fixtureValue("child_count")) as integer',
        'areas whose id is areaID': 'my fixtureAreas()',
        'class of areaTarget': 'my fixtureAreaClass()',
        'id of areaTarget': '(my fixtureValue("area_identity_id")) as text',
        'count of projects': 'count of (my fixtureAreaProjects())',
        'set areaCandidates to projects': 'set areaCandidates to my fixtureAreaProjects()',
        'set memberProject to contents of candidate': 'set memberProject to my fixtureMember(candidate as integer)',
        'id of memberProject': '(memberProject\'s objectForKey:"id") as text',
        'class of memberProject': 'my fixtureMemberClass(memberProject)',
        'area of memberProject': 'my fixtureMemberArea(memberProject)',
        'class of memberArea': 'my fixtureMemberAreaClass(memberArea)',
        'id of memberArea': '(memberArea\'s objectForKey:"area_id") as text',
    }
    for expression, replacement in replacements.items():
        expected_count = (2 if expression == 'id of target' else 3
                          if expression in ('tell application id "com.culturedcode.ThingsMac"', 'end tell') else 1)
        if source.count(expression) != expected_count:
            raise AssertionError('Independent verifier read contract changed: ' + expression)
        source = source.replace(expression, replacement)
    source = source.replace('on exactText(', 'property fixture : missing value\n\non exactText(', 1)
    source = source.replace('on run\n', FIXTURE_HANDLERS + '\non run\n', 1)
    if 'tell application' in source or 'projects whose' in source:
        raise AssertionError('Synthetic verifier must contain no application event target or live query')
    return source


def area_observed():
    return {**deepcopy(OBSERVED), 'area_id': 'expected-area', 'area_identity_id': 'expected-area',
            'area_class_code': 'tsaa', 'area_match_count': 1, 'area_projects': [
                {'id': OBSERVED['id'], 'class_code': 'tspt', 'area_id': 'expected-area', 'area_class_code': 'tsaa'}]}


def run_verifier(request=None, observed=None, raw=None):
    envelope = {'request': deepcopy(REQUEST if request is None else request),
                'observed': deepcopy(OBSERVED if observed is None else observed)}
    payload = json.dumps(envelope).encode() if raw is None else raw
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / 'synthetic-independent.applescript'
        script.write_text(synthetic_source())
        process = subprocess.run(['/usr/bin/osascript', str(script)], input=payload,
            capture_output=True, timeout=10, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
    if process.returncode:
        raise AssertionError('Synthetic independent AppleScript failed: ' + process.stderr.decode())
    return json.loads(process.stdout)
