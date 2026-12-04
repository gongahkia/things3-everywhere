use framework "Foundation"
use scripting additions

-- independent diagnostic control; no production creation helper is used.
on jsonText(value)
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:value options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end jsonText

on run
    set dispatchAttempted to false
    set acknowledged to false
    set returnedID to missing value
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 4096 then error number 7200
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        if request is missing value then error number 7200
        if not ((request's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7200
        set requestKeys to (request's allKeys()) as list
        if (count of requestKeys) is not 3 then error number 7200
        if requestKeys does not contain "project_id" or requestKeys does not contain "title" or requestKeys does not contain "execution" then error number 7200
        set idValue to request's objectForKey:"project_id"
        set titleValue to request's objectForKey:"title"
        set executionValue to request's objectForKey:"execution"
        repeat with textValue in {idValue, titleValue, executionValue}
            if not ((textValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
        end repeat
        set idRange to idValue's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
        if (|length| of idRange) is not (idValue's |length|() as integer) or (|length| of idRange) is 0 then error number 7200
        set requestedProjectID to idValue as text
        set controlTitle to titleValue as text
        set titleRange to titleValue's rangeOfString:"^THINGS3-EVERYWHERE-NATIVE-PROJECT-CONTROL-[A-F0-9]{12}$" options:1024
        if (|length| of titleRange) is not (titleValue's |length|() as integer) or (|length| of titleRange) is 0 then error number 7200
        set executionChoice to executionValue as text
        if executionChoice is not "preview" and executionChoice is not "execute" then error number 7200
        if executionChoice is "execute" then
            set optIn to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
            if optIn is missing value then error number 7101
            if (optIn as text) is not "true" then error number 7101
        end if
        with timeout of 15 seconds
            tell application id "com.culturedcode.ThingsMac"
                considering case
                    set projectMatches to projects whose id is requestedProjectID
                    if (count of projectMatches) is not 1 then error number 7201
                    set typedProject to a reference to project id requestedProjectID
                    if class of typedProject is not project then error number 7104
                    if (id of typedProject) is not requestedProjectID then error number 7105
                    if status of typedProject is not open then error number 7116
                end considering
                if executionChoice is "execute" then
                    set dispatchAttempted to true
                    -- begin native creation
                    tell project id requestedProjectID
                        set createdTask to make new to do with properties {name:controlTitle}
                    end tell
                    -- end native creation
                    set acknowledged to true
                    set returnedID to id of createdTask
                end if
            end tell
        end timeout
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:dispatchAttempted forKey:"dispatch_attempted"
        response's setObject:acknowledged forKey:"acknowledged"
        response's setObject:false forKey:"retry_safe"
        response's setObject:requestedProjectID forKey:"project_id"
        response's setObject:controlTitle forKey:"title"
        if executionChoice is "preview" then
            response's setObject:"preview" forKey:"outcome"
            response's setObject:true forKey:"project_eligible"
            response's setObject:1 forKey:"maximum_creation_dispatches_if_approved"
            response's setObject:{"READ_ONLY", "SEPARATE_APPROVAL_REQUIRED"} forKey:"execution_blockers"
        else
            response's setObject:returnedID forKey:"id"
            response's setObject:"acknowledged_unverified" forKey:"outcome"
        end if
        return my jsonText(response)
    on error number codeValue
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:codeValue forKey:"error_number"
        response's setObject:dispatchAttempted forKey:"dispatch_attempted"
        response's setObject:acknowledged forKey:"acknowledged"
        response's setObject:false forKey:"retry_safe"
        if returnedID is not missing value then response's setObject:returnedID forKey:"id"
        if dispatchAttempted then
            if acknowledged then
                response's setObject:"acknowledged_unverified" forKey:"outcome"
            else
                response's setObject:"unknown" forKey:"outcome"
            end if
        else
            response's setObject:"not_attempted" forKey:"outcome"
        end if
        return my jsonText(response)
    end try
end run
