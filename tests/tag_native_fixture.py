"""Exercise native tag scripts with every application event replaced by local handlers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

# Only stops a hung script; a busy machine can stretch wall time many times over.
WALL_SECONDS = 90

HANDLERS = '''
property fixture : missing value
property dispatchCount : 0
on fixtureValue(keyName)
    set failures to fixture's objectForKey:"failures"
    if failures is not missing value then
        set codeValue to failures's objectForKey:keyName
        if codeValue is not missing value then error number (codeValue as integer)
    end if
    return fixture's objectForKey:keyName
end fixtureValue
on fixtureTags()
    set values to my fixtureValue("tags")
    set candidates to {}
    repeat with ix from 0 to (values's |count|() as integer) - 1
        set end of candidates to ix
    end repeat
    return candidates
end fixtureTags
on fixtureCount()
    return ((my fixtureValue("tags"))'s |count|()) as integer
end fixtureCount
on fixtureRow(ix)
    return (my fixtureValue("tags"))'s objectAtIndex:ix
end fixtureRow
on fixtureID(ix)
    if ix is -1 then
        set value to my fixtureValue("returned_id")
        if (value's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
        return value as text
    end if
    if ix >= 1000 then return ((my fixtureRow(ix - 1000))'s objectForKey:"parent") as text
    return ((my fixtureRow(ix))'s objectForKey:"id") as text
end fixtureID
on fixtureClass(ix)
    if ix is -1 then
        set codeValue to (my fixtureValue("created_class")) as text
    else if ix >= 1000 then
        set codeValue to ((my fixtureRow(ix - 1000))'s objectForKey:"parent_class") as text
    else
        set codeValue to ((my fixtureRow(ix))'s objectForKey:"class_code") as text
    end if
    if codeValue is "tstg" then return «class tstg»
    if codeValue is "tstk" then return «class tstk»
    if codeValue is "tspt" then return «class tspt»
    if codeValue is "tsaa" then return «class tsaa»
    return «class cobj»
end fixtureClass
on fixtureName(ix)
    my fixtureValue("name")
    return ((my fixtureRow(ix))'s objectForKey:"name") as text
end fixtureName
on fixtureParent(ix)
    my fixtureValue("parent")
    set value to (my fixtureRow(ix))'s objectForKey:"parent"
    if (value's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
    return ix + 1000
end fixtureParent
on fixtureMatches(wantedID)
    set found to {}
    repeat with ix in my fixtureTags()
        if my exactText(my fixtureID(contents of ix), wantedID) then set end of found to contents of ix
    end repeat
    return found
end fixtureMatches
on fixtureMake(titleValue)
    set dispatchCount to dispatchCount + 1
    set errorValue to fixture's objectForKey:"make_error"
    if errorValue is not missing value then error number (errorValue as integer)
    return -1
end fixtureMake
'''


def native_tag(request, *, tags=(), enabled=False, returned_id='created-tag', created_class='tstg', failures=None,
               make_error=None, independent=False):
    path = 'scripts/check_created_tag.applescript' if independent else 'src/things3_everywhere/tag_creation.applescript'
    source = Path(path).read_text().replace('use scripting additions', 'use scripting additions\n' + HANDLERS)
    source = source.replace("        if (raw's |length|() as integer) > 8192 then error number 7113\n", "")
    source = source.replace("set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)",
        "set fixture to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)\n"
        "        set request to fixture's objectForKey:\"request\"")
    substitutions = {
        'tell application id "com.culturedcode.ThingsMac"': 'using terms from application id "com.culturedcode.ThingsMac"',
        'end tell': 'end using terms from',
        'count of tags': 'my fixtureCount()',
        'set candidates to tags': 'set candidates to my fixtureTags()',
        'tags whose id is targetID': 'my fixtureMatches(targetID)',
        'tags whose id is parentID': 'my fixtureMatches(parentID)',
        'tags whose id is expectedID': 'my fixtureMatches(expectedID)',
        'id of target': 'my fixtureID(target)',
        'class of target': 'my fixtureClass(target)',
        'name of target': 'my fixtureName(target)',
        'parent tag of target': 'my fixtureParent(target)',
        'id of parentObject': 'my fixtureID(parentObject)',
        'class of parentObject': 'my fixtureClass(parentObject)',
        'make new tag with properties {name:newTitle}': 'my fixtureMake(newTitle)',
        'id of newTag': 'my fixtureID(newTag)',
        'class of newTag': 'my fixtureClass(newTag)',
    }
    for old, new in substitutions.items():
        source = source.replace(old, new)
    if not independent:
        source = source.replace('    set encoded to ', '    response\'s setObject:dispatchCount forKey:"synthetic_dispatches"\n    set encoded to ')
    assert 'tell application' not in source and 'make new tag' not in source
    rows = [{'id': 'existing-tag', 'name': 'Existing', 'class_code': 'tstg', 'parent': None, 'parent_class': 'tstg', **row} for row in tags]
    envelope = {'request': request, 'tags': rows, 'returned_id': returned_id, 'created_class': created_class, 'failures': failures or {}}
    if make_error is not None:
        envelope['make_error'] = make_error
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory)/'synthetic-tag.applescript'
        script.write_text(source)
        result = subprocess.run(['/usr/bin/osascript', str(script)], input=json.dumps(envelope).encode(), capture_output=True,
            timeout=WALL_SECONDS, env={**os.environ, 'THINGS_ALLOW_WRITES': 'true' if enabled else 'false'})
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)
