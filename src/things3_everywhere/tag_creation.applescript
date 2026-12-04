use framework "Foundation"
use scripting additions

on exactText(leftValue, rightValue)
    set leftText to current application's NSString's stringWithString:leftValue
    set rightText to current application's NSString's stringWithString:rightValue
    return ((leftText's dataUsingEncoding:4)'s isEqualToData:(rightText's dataUsingEncoding:4)) as boolean
end exactText

on collidingNames(leftValue, rightValue)
    set leftText to (current application's NSString's stringWithString:leftValue)'s precomposedStringWithCompatibilityMapping()
    set rightText to (current application's NSString's stringWithString:rightValue)'s precomposedStringWithCompatibilityMapping()
    return (leftText's compare:rightText options:1) is 0
end collidingNames

on checkedID(value)
    if class of value is not text then error number 7105
    set nativeText to current application's NSString's stringWithString:value
    set matched to nativeText's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
    if (nativeText's |length|() as integer) is 0 or (|length| of matched) is not (nativeText's |length|() as integer) then error number 7105
    return value
end checkedID

on checkedTitle(fields)
    if not ((fields's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7103
    if (fields's allKeys() as list) is not {"title"} then error number 7103
    set value to fields's objectForKey:"title"
    if not ((value's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
    set scalarBytes to value's lengthOfBytesUsingEncoding:(current application's NSUTF32LittleEndianStringEncoding)
    if (scalarBytes as integer) is 0 or (scalarBytes as integer) > 320 then error number 7103
    set trimmed to value's stringByTrimmingCharactersInSet:(current application's NSCharacterSet's whitespaceAndNewlineCharacterSet())
    if not my exactText(value as text, trimmed as text) or (trimmed's |length|() as integer) is 0 then error number 7103
    set invalidRange to value's rangeOfString:"[,\\r\\n\\x{0}\\x{85}\\x{2028}\\x{2029}]" options:1024
    if (|length| of invalidRange) > 0 then error number 7103
    return value as text
end checkedTitle

on requireTag(itemClass, matchCount, actualID, expectedID)
    if itemClass is not «class tstg» then error number 7104
    if matchCount is not 1 then error number 7106
    if not my exactText(actualID, expectedID) then error number 7105
end requireTag

on checkedRows()
    set rows to current application's NSMutableArray's array()
    set parents to current application's NSMutableDictionary's dictionary()
    set nullValue to current application's NSNull's |null|()
    set nameBytes to 0
    tell application id "com.culturedcode.ThingsMac"
        if (count of tags) > 500 then error number 7111
        set candidates to tags
        if (count of candidates) > 500 then error number 7111
        repeat with candidate in candidates
            set target to contents of candidate
            set tagID to my checkedID(id of target)
            my requireTag(class of target, 1, tagID, tagID)
            if (parents's objectForKey:tagID) is not missing value then error number 7112
            set tagName to name of target
            set nativeName to current application's NSString's stringWithString:tagName
            set nameBytes to nameBytes + (nativeName's lengthOfBytesUsingEncoding:4)
            if nameBytes > 2000000 or (nativeName's |length|() as integer) > 20000 then error number 7113
            set parentID to nullValue
            set parentObject to parent tag of target
            if parentObject is not missing value then
                if class of parentObject is not «class tstg» then error number 7104
                set parentID to my checkedID(id of parentObject)
            end if
            parents's setObject:parentID forKey:tagID
            rows's addObject:{"tag", tagID, tagName, parentID, nullValue, nullValue}
        end repeat
    end tell
    set verifiedIDs to current application's NSMutableSet's |set|()
    repeat with startID in (parents's allKeys() as list)
        set seen to current application's NSMutableSet's |set|()
        set nextID to contents of startID
        repeat until nextID is nullValue
            if (verifiedIDs's containsObject:nextID) as boolean then exit repeat
            if (seen's containsObject:nextID) as boolean then error number 7206
            seen's addObject:nextID
            set nextID to parents's objectForKey:nextID
            if nextID is missing value then error number 7206
        end repeat
        verifiedIDs's unionSet:seen
    end repeat
    return rows
end checkedRows

on tagPreflight(titleValue)
    set rows to my checkedRows()
    return my tagPreflightRows(titleValue, rows)
end tagPreflight

on tagPreflightRows(titleValue, rows)
    set exactCount to 0
    set ambiguousCount to 0
    repeat with rowValue in (rows as list)
        set tagName to item 3 of rowValue
        if my exactText(tagName, titleValue) then
            set exactCount to exactCount + 1
        else if my collidingNames(tagName, titleValue) then
            set ambiguousCount to ambiguousCount + 1
        end if
    end repeat
    return {scanned_count:(rows's |count|() as integer), exact_name_matches:exactCount, ambiguous_name_matches:ambiguousCount, scope:"application_tags", complete:true}
end tagPreflightRows

on inspectTag(targetID, response)
    tell application id "com.culturedcode.ThingsMac"
        considering case
            if (count of tags) > 500 then error number 7111
            set exactTags to tags whose id is targetID
            if (count of exactTags) is 0 then error number 7115
            set target to item 1 of exactTags
            my requireTag(class of target, count of exactTags, id of target, targetID)
            set tagName to name of target
            if (length of tagName) > 20000 then error number 7113
            set parentID to current application's NSNull's |null|()
            set parentObject to parent tag of target
            if parentObject is not missing value then
                if class of parentObject is not «class tstg» then error number 7104
                set parentID to my checkedID(id of parentObject)
                set parentMatches to tags whose id is parentID
                my requireTag(class of parentObject, count of parentMatches, id of parentObject, parentID)
                if my exactText(parentID, targetID) then error number 7206
            end if
        end considering
    end tell
    set detail to current application's NSMutableDictionary's dictionary()
    detail's setObject:"tag" forKey:"kind"
    detail's setObject:targetID forKey:"id"
    detail's setObject:tagName forKey:"name"
    detail's setObject:parentID forKey:"parent_tag_id"
    response's setObject:detail forKey:"tag"
    response's setObject:"tstg" forKey:"class_code"
    response's setObject:1 forKey:"typed_matches"
    response's setObject:"application_tags" forKey:"membership"
end inspectTag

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
            if operation is "workspace_collections" then
                if (count of keys) is not 2 or ((request's objectForKey:"kind") as text) is not "tag" then error number 7103
                response's setObject:(my checkedRows()) forKey:"rows"
            else if operation is "inspect_tag" or operation is "inspect_tag_usage" then
                if (count of keys) is not 2 or keys does not contain "id" then error number 7103
                set targetID to my checkedID((request's objectForKey:"id") as text)
                my inspectTag(targetID, response)
                if operation is "inspect_tag_usage" then
                    set rows to my checkedRows()
                    response's setObject:rows forKey:"rows"
                    set detail to response's objectForKey:"tag"
                    set observedName to (detail's objectForKey:"name") as text
                    response's setObject:(my tagPreflightRows(observedName, rows)) forKey:"preflight"
                end if
            else if operation is "prepare_tag" or operation is "create_tag" then
                set allowedKeys to {"operation", "fields"}
                if operation is "create_tag" then set end of allowedKeys to "execution"
                if (count of keys) is not (count of allowedKeys) then error number 7103
                repeat with keyName in keys
                    if allowedKeys does not contain (keyName as text) then error number 7103
                end repeat
                set newTitle to my checkedTitle(request's objectForKey:"fields")
                if operation is "create_tag" then
                    set optIn to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                    if optIn is missing value then error number 7101
                    if (optIn as text) is not "true" then error number 7101
                    if ((request's objectForKey:"execution") as text) is not "execute" then error number 7101
                end if
                set preflight to my tagPreflight(newTitle)
                response's setObject:preflight forKey:"preflight"
                if operation is "create_tag" then
                    if exact_name_matches of preflight is not 0 then error number 7204
                    if ambiguous_name_matches of preflight is not 0 then error number 7205
                    set writeStarted to true
                    tell application id "com.culturedcode.ThingsMac"
                        set newTag to make new tag with properties {name:newTitle}
                        set acknowledged to true
                        set newID to my checkedID(id of newTag)
                        response's setObject:newID forKey:"id"
                        my requireTag(class of newTag, 1, newID, newID)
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
