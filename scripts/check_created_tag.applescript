use framework "Foundation"
use scripting additions

-- independent exact-ID reader; never creates, assigns or repairs a tag.
on exactText(leftValue, rightValue)
    set leftText to current application's NSString's stringWithString:leftValue
    set rightText to current application's NSString's stringWithString:rightValue
    return ((leftText's dataUsingEncoding:4)'s isEqualToData:(rightText's dataUsingEncoding:4)) as boolean
end exactText

on run
    set resultValue to current application's NSMutableDictionary's dictionary()
    resultValue's setObject:false forKey:"verified"
    set stage to "input"
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 8192 then error number 7113
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        if not ((request's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7103
        set keys to request's allKeys() as list
        if (count of keys) is not 2 or keys does not contain "tag_id" or keys does not contain "fields" then error number 7103
        set idValue to request's objectForKey:"tag_id"
        if not ((idValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
        set matched to idValue's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
        if (idValue's |length|() as integer) is 0 or (|length| of matched) is not (idValue's |length|() as integer) then error number 7103
        set expectedID to idValue as text
        set fields to request's objectForKey:"fields"
        if not ((fields's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7103
        if (fields's allKeys() as list) is not {"title"} then error number 7103
        set titleValue to fields's objectForKey:"title"
        if not ((titleValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7103
        set scalarBytes to titleValue's lengthOfBytesUsingEncoding:(current application's NSUTF32LittleEndianStringEncoding)
        if (scalarBytes as integer) is 0 or (scalarBytes as integer) > 320 then error number 7103
        set trimmed to titleValue's stringByTrimmingCharactersInSet:(current application's NSCharacterSet's whitespaceAndNewlineCharacterSet())
        if not my exactText(titleValue as text, trimmed as text) or (trimmed's |length|() as integer) is 0 then error number 7103
        set invalidRange to titleValue's rangeOfString:"[,\\r\\n\\x{0}\\x{85}\\x{2028}\\x{2029}]" options:1024
        if (|length| of invalidRange) > 0 then error number 7103
        set expectedName to titleValue as text
        with timeout of 15 seconds
            tell application id "com.culturedcode.ThingsMac"
                considering case
                    set stage to "typed_identity"
                    if (count of tags) > 500 then error number 7111
                    set matches to tags whose id is expectedID
                    if (count of matches) is not 1 then error number 7106
                    set target to item 1 of matches
                    if class of target is not «class tstg» then error number 7104
                    if not my exactText(id of target, expectedID) then error number 7105
                    resultValue's setObject:(id of target) forKey:"id"
                    resultValue's setObject:"tstg" forKey:"class_code"
                    resultValue's setObject:1 forKey:"typed_matches"
                    resultValue's setObject:"application_tags" forKey:"membership"
                    set stage to "name_read_compare"
                    set nameMatches to my exactText(name of target, expectedName)
                    resultValue's setObject:nameMatches forKey:"name_matches"
                    set stage to "parent_read"
                    set parentObject to parent tag of target
                    set parentAbsent to parentObject is missing value
                    resultValue's setObject:parentAbsent forKey:"parent_absent"
                    resultValue's setObject:(nameMatches and parentAbsent) forKey:"verified"
                end considering
            end tell
        end timeout
    on error number codeValue
        resultValue's setObject:codeValue forKey:"error_number"
        resultValue's setObject:stage forKey:"verification_stage"
    end try
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:resultValue options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
