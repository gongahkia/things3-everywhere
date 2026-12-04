use framework "Foundation"
use scripting additions

-- independent read-only observation of an exact returned project ID.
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

on run
    set observation to current application's NSMutableDictionary's dictionary()
    observation's setObject:false forKey:"verified"
    set stage to "input"
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 8192 then error number 7113
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        set keys to request's allKeys() as list
        if (count of keys) is not 2 or keys does not contain "area_id" or keys does not contain "fields" then error number 7103
        set idValue to request's objectForKey:"area_id"
        if not ((idValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
        set expectedID to idValue as text
        set nativeID to current application's NSString's stringWithString:expectedID
        set checked to nativeID's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
        if (|length| of checked) is 0 or (|length| of checked) is not (nativeID's |length|() as integer) then error number 7103
        set fields to request's objectForKey:"fields"
        if (fields's allKeys() as list) is not {"title"} then error number 7103
        set expectedName to fields's objectForKey:"title"
        if not ((expectedName's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
        set nameBytes to expectedName's lengthOfBytesUsingEncoding:(current application's NSUTF32LittleEndianStringEncoding)
        if (nameBytes as integer) is 0 or (nameBytes as integer) > 2000 then error number 7103
        with timeout of 15 seconds
            tell application id "com.culturedcode.ThingsMac"
                set stage to "typed_identity"
                set matches to areas whose id is expectedID
                if (count of matches) is not 1 then error number 7106
                set target to item 1 of matches
                my requireArea(class of target, count of matches, id of target, expectedID)
                observation's setObject:(id of target) forKey:"id"
                observation's setObject:true forKey:"typed_identity_verified"
                observation's setObject:(count of matches) forKey:"typed_matches"
                observation's setObject:"tsaa" forKey:"class_code"
                set stage to "name_read_compare"
                set nameMatch to my exactText(name of target, expectedName as text)
                set stage to "tags_read"
                if (count of tags of target) > 100 then error number 7113
                set tagNames to name of tags of target
                set tagsEmpty to (count of tagNames) is 0
                set stage to "child_count_read"
                set taskCount to count of to dos of target
                if taskCount > 500 then error number 7113
                set stage to "project_count_read"
                if (count of projects) > 500 then error number 7113
                set projectCount to 0
                repeat with candidate in projects
                    set childProject to contents of candidate
                    if class of childProject is not «class tspt» then error number 7104
                    set parentArea to area of childProject
                    if parentArea is not missing value then
                        if my exactText(id of parentArea, expectedID) then set projectCount to projectCount + 1
                    end if
                end repeat
            end tell
        end timeout
        observation's setObject:nameMatch forKey:"name_matches"
        observation's setObject:tagsEmpty forKey:"observed_tags_empty"
        observation's setObject:taskCount forKey:"area_collection_task_count"
        observation's setObject:projectCount forKey:"project_count"
        observation's setObject:(nameMatch and tagsEmpty and taskCount is 0 and projectCount is 0) forKey:"verified"
    on error number codeValue
        observation's setObject:codeValue forKey:"error_number"
        observation's setObject:stage forKey:"verification_stage"
    end try
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:observation options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
