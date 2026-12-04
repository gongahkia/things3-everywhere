"""Run the production reverse scan with synthetic read handlers, never Things events."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from independent_project_fixture import FIXTURE_HANDLERS


def handler(source, name):
    return 'on ' + name + '(' + source.split('on ' + name + '(', 1)[1].split('end ' + name, 1)[0] + 'end ' + name + '\n'


def synthetic_source():
    native = Path('src/things3_everywhere/things.applescript').read_text()
    source = handler(native, 'projectAreaMembership')
    replacements = {
        'tell application id "com.culturedcode.ThingsMac"': 'using terms from application id "com.culturedcode.ThingsMac"',
        'end tell': 'end using terms from',
        'my scopedContainer(scope)': 'my fixtureCheckedArea(areaID)',
        'count of projects': 'count of (my fixtureAreaProjects())',
        'set candidates to projects': 'set candidates to my fixtureAreaProjects()',
        'set memberProject to contents of candidate': 'set memberProject to my fixtureMember(candidate as integer)',
        'id of memberProject': '(memberProject\'s objectForKey:"id") as text',
        'class of memberProject': 'my fixtureMemberClass(memberProject)',
        'area of memberProject': 'my fixtureMemberArea(memberProject)',
        'class of memberArea': 'my fixtureMemberAreaClass(memberArea)',
        'id of memberArea': '(memberArea\'s objectForKey:"area_id") as text',
    }
    for key, value in replacements.items():
        assert source.count(key) == (2 if key == 'my scopedContainer(scope)' else 1), key
        source = source.replace(key, value)
    source = ('use framework "Foundation"\nuse scripting additions\nproperty fixture : missing value\nproperty areaReads : 0\n'
              + handler(native, 'projectTitleEquals') + handler(native, 'requireCreationMatch')
              + handler(native, 'requireCollectionIdentity') + FIXTURE_HANDLERS + source + '''
on fixtureCheckedArea(areaID)
    set areaReads to areaReads + 1
    set disappears to fixture's objectForKey:"area_disappears"
    if disappears is not missing value and areaReads > 1 then
        if disappears as boolean then error number 7115
    end if
    my requireCollectionIdentity("area", my fixtureAreaClass(), (my fixtureValue("area_match_count")) as integer, (my fixtureValue("area_identity_id")) as text, areaID)
    return 1
end fixtureCheckedArea

on run
    set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
    set fixture to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
    set response to current application's NSMutableDictionary's dictionary()
    try
        response's setObject:(my projectAreaMembership("expected-area", "synthetic-project")) forKey:"membership"
    on error number codeValue
        response's setObject:codeValue forKey:"error_number"
    end try
    response's setObject:areaReads forKey:"area_reads"
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:response options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
''')
    assert 'tell application' not in source and 'to projects' not in source
    return source


def observe(observed):
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / 'synthetic-area-project-scan.applescript'
        script.write_text(synthetic_source())
        result = subprocess.run(['/usr/bin/osascript', str(script)], input=json.dumps(observed).encode(),
            capture_output=True, timeout=10, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)
