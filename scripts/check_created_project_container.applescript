use framework "Foundation"
use scripting additions

-- independent read-only observation of an exact returned project ID.
on exactText(leftValue, rightValue)
    set leftText to current application's NSString's stringWithString:leftValue
    set rightText to current application's NSString's stringWithString:rightValue
    return ((leftText's dataUsingEncoding:4)'s isEqualToData:(rightText's dataUsingEncoding:4)) as boolean
end exactText

on dateText(value)
    if value is missing value then return current application's NSNull's |null|()
    set yy to (year of value as integer) as text
    set mm to text -2 thru -1 of ("0" & ((month of value as integer) as text))
    set dd to text -2 thru -1 of ("0" & ((day of value as integer) as text))
    return current application's NSString's stringWithString:((text -4 thru -1 of ("0000" & yy)) & "-" & mm & "-" & dd)
end dateText

on exactTags(actualTags, expectedTags)
    if (count of actualTags) is not (count of expectedTags) then return false
    repeat with expected in expectedTags
        set found to false
        repeat with actual in actualTags
            if my exactText(actual as text, expected as text) then set found to true
        end repeat
        if not found then return false
    end repeat
    return true
end exactTags

on requireProject(itemClass, matchCount, actualID, expectedID)
    if itemClass is not «class tspt» then error number 7104
    if matchCount is not 1 then error number 7106
    if not my exactText(actualID, expectedID) then error number 7105
end requireProject

on checkedArea(areaID)
    tell application id "com.culturedcode.ThingsMac"
        set exactAreas to areas whose id is areaID
        if (count of exactAreas) is not 1 then error number 7106
        set areaTarget to item 1 of exactAreas
        if class of areaTarget is not «class tsaa» then error number 7104
        if not my exactText(id of areaTarget, areaID) then error number 7105
    end tell
    return areaTarget
end checkedArea

on areaProjectMembership(areaID, projectID)
    set areaTarget to my checkedArea(areaID)
    set seenIDs to current application's NSMutableSet's |set|()
    set memberCount to 0
    tell application id "com.culturedcode.ThingsMac"
        if (count of projects) > 500 then error number 7113
        set areaCandidates to projects
        if (count of areaCandidates) > 500 then error number 7113
        repeat with candidate in areaCandidates
            set memberProject to contents of candidate
            set memberID to id of memberProject
            my requireProject(class of memberProject, 1, memberID, memberID)
            if (seenIDs's containsObject:memberID) as boolean then error number 7106
            seenIDs's addObject:memberID
            set memberArea to area of memberProject
            if memberArea is not missing value then
                if class of memberArea is not «class tsaa» then error number 7104
                if my exactText(id of memberArea, areaID) and my exactText(memberID, projectID) then set memberCount to memberCount + 1
            end if
        end repeat
    end tell
    set areaTarget to my checkedArea(areaID)
    return memberCount
end areaProjectMembership

on run
    set observation to current application's NSMutableDictionary's dictionary()
    observation's setObject:false forKey:"verified"
    set stage to "input"
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 100000 then error number 7113
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        if request is missing value then error number 7200
        set keys to (request's allKeys()) as list
        repeat with keyName in keys
            if {"project_id", "fields", "area_id"} does not contain (keyName as text) then error number 7200
        end repeat
        set projectID to request's objectForKey:"project_id"
        if not ((projectID's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
        set projectID to (request's objectForKey:"project_id") as text
        set idText to current application's NSString's stringWithString:projectID
        set idRange to idText's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
        if (idText's |length|() as integer) is 0 or (|length| of idRange) is not (idText's |length|() as integer) then error number 7200
        set fields to request's objectForKey:"fields"
        set fieldKeys to (fields's allKeys()) as list
        repeat with keyName in fieldKeys
            if {"title", "notes", "tags", "deadline"} does not contain (keyName as text) then error number 7200
        end repeat
        set titleValue to fields's objectForKey:"title"
        if not ((titleValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
        if (titleValue's |length|() as integer) is 0 or (titleValue's |length|() as integer) > 1000 then error number 7200
        set expectedTitle to titleValue as text
        set expectedNotes to ""
        if fieldKeys contains "notes" then
            set noteValue to fields's objectForKey:"notes"
            if not ((noteValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
            if (noteValue's |length|() as integer) > 20000 then error number 7113
            set expectedNotes to noteValue as text
        end if
        set expectedTags to {}
        if fieldKeys contains "tags" then
            set tagValues to fields's objectForKey:"tags"
            if not ((tagValues's isKindOfClass:(current application's NSArray)) as boolean) then error number 7200
            if (tagValues's |count|() as integer) > 25 then error number 7113
            set expectedTags to tagValues as list
        end if
        set expectedDeadline to current application's NSNull's |null|()
        if fieldKeys contains "deadline" then set expectedDeadline to fields's objectForKey:"deadline"
        set expectedArea to current application's NSNull's |null|()
        if keys contains "area_id" then
            set expectedArea to request's objectForKey:"area_id"
            if not ((expectedArea's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
            set areaRange to expectedArea's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
            if (expectedArea's |length|() as integer) is 0 or (|length| of areaRange) is not (expectedArea's |length|() as integer) then error number 7200
        end if
        with timeout of 15 seconds
            tell application id "com.culturedcode.ThingsMac"
                considering case
                    set stage to "typed_identity"
                    set exactProjects to projects whose id is projectID
                    if (count of exactProjects) is not 1 then error number 7106
                    set target to item 1 of exactProjects
                    my requireProject(class of target, count of exactProjects, id of target, projectID)
                    observation's setObject:(id of target) forKey:"id"
                    observation's setObject:true forKey:"typed_identity_verified"
                    observation's setObject:(count of exactProjects) forKey:"typed_matches"
                    set stage to "title_read"
                    set observedTitle to name of target
                    set stage to "title_compare"
                    set titleMatch to my exactText(observedTitle, expectedTitle)
                    set stage to "notes_read"
                    set observedNotes to notes of target
                    set stage to "notes_compare"
                    set notesMatch to my exactText(observedNotes, expectedNotes)
                    set stage to "tags_read"
                    set observedTags to name of tags of target
                    set stage to "tags_compare"
                    set tagsMatch to my exactTags(observedTags, expectedTags)
                    set stage to "deadline_read"
                    set observedDeadline to due date of target
                    set stage to "deadline_convert"
                    set actualDeadline to my dateText(observedDeadline)
                    set stage to "deadline_compare"
                    set deadlineMatch to (actualDeadline's isEqual:expectedDeadline) as boolean
                    set stage to "status_read"
                    set observedStatus to status of target
                    set stage to "status_compare"
                    set statusOpen to observedStatus is open
                    observation's setObject:titleMatch forKey:"title_matches"
                    observation's setObject:notesMatch forKey:"notes_matches"
                    observation's setObject:tagsMatch forKey:"tags_match"
                    observation's setObject:deadlineMatch forKey:"deadline_matches"
                    observation's setObject:statusOpen forKey:"status_open"
                    set actualArea to current application's NSNull's |null|()
                    set stage to "area_read"
                    set parentArea to area of target
                    if parentArea is not missing value then
                        set stage to "area_id_read"
                        set actualArea to (current application's NSString's stringWithString:(id of parentArea))
                    end if
                    set stage to "area_compare"
                    set areaMatch to (actualArea's isEqual:expectedArea) as boolean
                    set stage to "child_count_read"
                    set childCount to count of to dos of target
                    observation's setObject:areaMatch forKey:"area_matches"
                    observation's setObject:childCount forKey:"child_count"
                    set membershipMatch to true
                    if keys contains "area_id" then
                        set stage to "area_membership_read"
                        set projectMatches to my areaProjectMembership(expectedArea as text, projectID)
                        observation's setObject:projectMatches forKey:"area_project_matches"
                        observation's setObject:"tsaa" forKey:"area_class_code"
                        observation's setObject:1 forKey:"area_typed_matches"
                        observation's setObject:"application_projects_direct_area_scan" forKey:"area_membership_source"
                        set membershipMatch to projectMatches is 1
                    end if
                    observation's setObject:(titleMatch and notesMatch and tagsMatch and deadlineMatch and statusOpen and areaMatch and membershipMatch and childCount is 0) forKey:"verified"
                end considering
            end tell
        end timeout
    on error number codeValue
        observation's setObject:codeValue forKey:"error_number"
        observation's setObject:stage forKey:"verification_stage"
    end try
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:observation options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
