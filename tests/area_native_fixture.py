"""Execute native write gates/receipts with every Things event replaced by local handlers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def synthetic_area_native(request, *, enabled=True, duplicate=False, returned_id='synthetic-area', kind='tsaa'):
    source = Path('src/things3_everywhere/area_creation.applescript').read_text()
    start = source.index('on areaPreflight(')
    end = source.index('on run\n', start)
    source = source[:start] + '''
property fixture : missing value
property dispatchCount : 0

on areaPreflight(titleValue)
    set duplicateCount to (fixture's objectForKey:"duplicates") as integer
    return {scanned_count:duplicateCount, exact_name_matches:duplicateCount, scope:"application_areas"}
end areaPreflight

on inspectArea(targetID, response)
    error number 7103
end inspectArea

on syntheticMake(titleValue)
    set dispatchCount to dispatchCount + 1
    return 1
end syntheticMake

on syntheticID()
    set value to fixture's objectForKey:"returned_id"
    if (value's isEqual:(current application's NSNull's |null|())) as boolean then return missing value
    return value as text
end syntheticID

on syntheticClass()
    if ((fixture's objectForKey:"kind") as text) is "tsaa" then return «class tsaa»
    return «class tspt»
end syntheticClass

''' + source[end:]
    source = source.replace('set request to current application\'s NSJSONSerialization\'s JSONObjectWithData:raw options:0 |error|:(missing value)',
        'set fixture to current application\'s NSJSONSerialization\'s JSONObjectWithData:raw options:0 |error|:(missing value)\n'
        '        set request to fixture\'s objectForKey:"request"')
    replacements = {
        'tell application id "com.culturedcode.ThingsMac"': 'using terms from application id "com.culturedcode.ThingsMac"',
        'end tell': 'end using terms from',
        'make new area with properties {name:newTitle}': 'my syntheticMake(newTitle)',
        'id of newArea': 'my syntheticID()', 'class of newArea': 'my syntheticClass()',
    }
    for expression, replacement in replacements.items():
        assert source.count(expression) == 1, expression
        source = source.replace(expression, replacement)
    source = source.replace('    set encoded to ', '    response\'s setObject:dispatchCount forKey:"synthetic_dispatches"\n    set encoded to ')
    assert 'tell application' not in source and 'make new area' not in source
    envelope = {'request': request, 'duplicates': int(duplicate), 'returned_id': returned_id, 'kind': kind}
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / 'synthetic-native-area.applescript'
        script.write_text(source)
        process = subprocess.run(['/usr/bin/osascript', str(script)], input=json.dumps(envelope).encode(),
            capture_output=True, timeout=10,
            env={**os.environ, 'THINGS_ALLOW_WRITES': 'true' if enabled else 'false'})
    assert process.returncode == 0, process.stderr.decode()
    return json.loads(process.stdout)
