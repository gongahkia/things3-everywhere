use framework "Foundation"
use scripting additions

on exactText(leftValue, rightValue)
    set leftText to current application's NSString's stringWithString:leftValue
    set rightText to current application's NSString's stringWithString:rightValue
    return ((leftText's dataUsingEncoding:4)'s isEqualToData:(rightText's dataUsingEncoding:4)) as boolean
end exactText

on requireArea(itemClass, matchCount, actualID, expectedID)
    if itemClass is not «class tsaa» then error number 7104
    if matchCount is not 1 then error number 7106
    if not my exactText(actualID, expectedID) then error number 7105
end requireArea

on checkedID(value)
    if class of value is not text then error number 7105
    set idText to current application's NSString's stringWithString:value
    set idRange to idText's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
    if (idText's |length|() as integer) is 0 or (|length| of idRange) is not (idText's |length|() as integer) then error number 7105
    return value
end checkedID

on checkedTitle(fields)
    if not ((fields's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7103
    if (fields's allKeys() as list) is not {"title"} then error number 7103
    set value to fields's objectForKey:"title"
    if not ((value's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
    set scalarBytes to value's lengthOfBytesUsingEncoding:(current application's NSUTF32LittleEndianStringEncoding)
    if (scalarBytes as integer) is 0 or (scalarBytes as integer) > 2000 then error number 7103
    set blankRange to value's rangeOfString:"^\\s*$" options:1024
    if (|length| of blankRange) is (value's |length|() as integer) then error number 7103
    set nulRange to value's rangeOfString:(character id 0)
    if (|length| of nulRange) > 0 then error number 7103
    return value as text
end checkedTitle

on areaPreflight(titleValue)
    set scannedCount to 0
    set exactCount to 0
    set nameBytes to 0
    set seen to current application's NSMutableSet's |set|()
    tell application id "com.culturedcode.ThingsMac"
        if (count of areas) > 500 then error number 7113
        if (count of projects) > 500 then error number 7113
        set candidates to areas
        repeat with candidate in candidates
            set target to contents of candidate
            set targetID to my checkedID(id of target)
            my requireArea(class of target, 1, targetID, targetID)
            if (seen's containsObject:targetID) as boolean then error number 7106
            seen's addObject:targetID
            set itemName to name of target
            set nativeName to current application's NSString's stringWithString:itemName
            set nameBytes to nameBytes + (nativeName's lengthOfBytesUsingEncoding:4)
            if nameBytes > 2000000 then error number 7113
            set scannedCount to scannedCount + 1
            if my exactText(itemName, titleValue) then set exactCount to exactCount + 1
        end repeat
    end tell
    return {scanned_count:scannedCount, exact_name_matches:exactCount, scope:"application_areas"}
end areaPreflight

on inspectArea(targetID, response)
    tell application id "com.culturedcode.ThingsMac"
        set exactAreas to areas whose id is targetID
        if (count of exactAreas) is 0 then error number 7115
        if (count of exactAreas) is not 1 then error number 7106
        set target to item 1 of exactAreas
        my requireArea(class of target, count of exactAreas, id of target, targetID)
        set itemName to name of target
        if (length of itemName) > 1000 then error number 7113
        if (count of tags of target) > 100 then error number 7113
        set observedTags to name of tags of target
        repeat with tagName in observedTags
            if (length of (tagName as text)) > 1000 then error number 7113
        end repeat
        if (count of to dos of target) > 500 then error number 7113
        set directCount to 0
        repeat with candidate in to dos of target
            set child to contents of candidate
            if class of child is not «class tstk» and class of child is not «class tslt» and class of child is not «class tspt» then error number 7104
            if (class of child is «class tstk» or class of child is «class tslt») and project of child is missing value then
                set parentArea to area of child
                if parentArea is missing value then error number 7105
                if not my exactText(id of parentArea, targetID) then error number 7105
                set directCount to directCount + 1
            end if
        end repeat
        -- area does not declare projects; use supported application projects and direct parents.
        if (count of projects) > 500 then error number 7113
        set projectCount to 0
        repeat with candidate in projects
            set childProject to contents of candidate
            if class of childProject is not «class tspt» then error number 7104
            set parentArea to area of childProject
            if parentArea is not missing value then
                if my exactText(id of parentArea, targetID) then set projectCount to projectCount + 1
            end if
        end repeat
    end tell
    set detail to current application's NSMutableDictionary's dictionary()
    detail's setObject:"area" forKey:"kind"
    detail's setObject:targetID forKey:"id"
    detail's setObject:itemName forKey:"name"
    detail's setObject:observedTags forKey:"tags"
    response's setObject:detail forKey:"collection"
    response's setObject:1 forKey:"typed_matches"
    response's setObject:"tsaa" forKey:"class_code"
    response's setObject:directCount forKey:"direct_task_count"
    response's setObject:projectCount forKey:"project_count"
end inspectArea

on run
    set response to current application's NSMutableDictionary's dictionary()
    response's setObject:false forKey:"ok"
    set writeStarted to false
    set acknowledged to false
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 8192 then error number 7113
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        set operation to (request's objectForKey:"operation") as text
        set keys to request's allKeys() as list
        with timeout of 15 seconds
            if operation is "inspect_area" then
                if (count of keys) is not 2 or keys does not contain "id" then error number 7103
                set targetID to my checkedID((request's objectForKey:"id") as text)
                my inspectArea(targetID, response)
            else if operation is "prepare_area" or operation is "create_area" then
                set allowedKeys to {"operation", "fields"}
                if operation is "create_area" then set end of allowedKeys to "execution"
                if (count of keys) is not (count of allowedKeys) then error number 7103
                repeat with keyName in keys
                    if allowedKeys does not contain (keyName as text) then error number 7103
                end repeat
                set newTitle to my checkedTitle(request's objectForKey:"fields")
                if operation is "create_area" then
                    set optIn to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                    if optIn is missing value then error number 7101
                    if (optIn as text) is not "true" then error number 7101
                    if ((request's objectForKey:"execution") as text) is not "execute" then error number 7101
                end if
                set preflight to my areaPreflight(newTitle)
                response's setObject:preflight forKey:"preflight"
                if operation is "create_area" then
                    if exact_name_matches of preflight is not 0 then error number 7203
                    set writeStarted to true
                    tell application id "com.culturedcode.ThingsMac"
                        set newArea to make new area with properties {name:newTitle}
                        set acknowledged to true
                        set newID to my checkedID(id of newArea)
                        response's setObject:newID forKey:"id"
                        my requireArea(class of newArea, 1, newID, newID)
                    end tell
                end if
            else
                error number 7103
            end if
        end timeout
        response's setObject:true forKey:"ok"
    on error number codeValue
        response's setObject:codeValue forKey:"error_number"
    end try
    response's setObject:writeStarted forKey:"write_started"
    response's setObject:acknowledged forKey:"creation_acknowledged"
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:response options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
