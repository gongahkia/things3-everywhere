use framework "Foundation"
use scripting additions

-- read-only independent check for one project or direct-area creation.
on classCode(itemClass)
    if itemClass is «class tstk» then return "tstk"
    if itemClass is «class tslt» then return "tslt"
    if itemClass is «class tspt» then return "tspt"
    return "unrecognized"
end classCode

on requireIndependentIdentity(itemClass, actualID, expectedID, taskCount, isProject)
    if itemClass is not «class tstk» and itemClass is not «class tslt» then error number 7104
    if isProject then error number 7104
    if taskCount is not 1 then error number 7106
    considering case
        if actualID is not expectedID then error number 7105
    end considering
end requireIndependentIdentity

on requireIndependentPlacement(actualProjectID, expectedProjectID, projectCount, inboxCount)
    considering case
        if actualProjectID is not expectedProjectID then error number 7203
    end considering
    if projectCount is not 1 or inboxCount is not 0 then error number 7203
end requireIndependentPlacement

on requireIndependentAreaPlacement(actualAreaID, expectedAreaID, actualProjectID, areaCount, inboxCount)
    if actualProjectID is not missing value then error number 7203
    considering case
        if actualAreaID is not expectedAreaID then error number 7203
    end considering
    if areaCount is not 1 or inboxCount is not 0 then error number 7203
end requireIndependentAreaPlacement

on exactText(leftValue, rightValue)
    set leftString to current application's NSString's stringWithString:leftValue
    set rightString to current application's NSString's stringWithString:rightValue
    set leftBytes to leftString's dataUsingEncoding:4
    set rightBytes to rightString's dataUsingEncoding:4
    return (leftBytes's isEqualToData:rightBytes) as boolean
end exactText

on containsExactTag(tagNames, candidate)
    repeat with tagName in tagNames
        if my exactText(tagName as text, candidate) then return true
    end repeat
    return false
end containsExactTag

on exactTagSet(actualTags, expectedTags)
    repeat with candidate in actualTags
        if not (my containsExactTag(expectedTags, candidate as text)) then return false
    end repeat
    repeat with candidate in expectedTags
        if not (my containsExactTag(actualTags, candidate as text)) then return false
    end repeat
    return true
end exactTagSet

on independentDateText(value)
    if value is missing value then return missing value
    set yearText to (year of value as integer) as text
    set monthText to text -2 thru -1 of ("0" & ((month of value as integer) as text))
    set dayText to text -2 thru -1 of ("0" & ((day of value as integer) as text))
    return (text -4 thru -1 of ("0000" & yearText)) & "-" & monthText & "-" & dayText
end independentDateText

on exactDeadline(actualDeadline, expectedDeadline)
    if actualDeadline is missing value or expectedDeadline is missing value then return actualDeadline is missing value and expectedDeadline is missing value
    return my exactText(actualDeadline, expectedDeadline)
end exactDeadline

on run
    set response to current application's NSMutableDictionary's dictionary()
    set stage to "input_validation"
    response's setObject:false forKey:"verified"
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        if (raw's |length|() as integer) > 200000 then error number 7200
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        if request is missing value then error number 7200
        if not ((request's isKindOfClass:(current application's NSDictionary)) as boolean) then error number 7200
        set keys to (request's allKeys()) as list
        if keys does not contain "task_id" or keys does not contain "title" then error number 7200
        if (keys contains "project_id") is (keys contains "area_id") then error number 7200
        set destinationKey to "project_id"
        if keys contains "area_id" then set destinationKey to "area_id"
        repeat with keyName in keys
            if {"task_id", "project_id", "area_id", "title", "notes", "tags", "deadline"} does not contain (keyName as text) then error number 7200
        end repeat
        repeat with keyName in {"task_id", destinationKey, "title"}
            set textValue to request's objectForKey:(keyName as text)
            if not ((textValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
            if (keyName as text) is "title" then
                if (textValue's |length|() as integer) is 0 or (textValue's |length|() as integer) > 1000 then error number 7200
            else
                set idRange to textValue's rangeOfString:"^[A-Za-z0-9._-]{1,128}$" options:1024
                if (|length| of idRange) is 0 or (|length| of idRange) is not (textValue's |length|() as integer) then error number 7200
            end if
        end repeat
        set targetID to (request's objectForKey:"task_id") as text
        set destinationID to (request's objectForKey:destinationKey) as text
        set expectedTitle to (request's objectForKey:"title") as text
        set expectedNotes to ""
        if keys contains "notes" then
            set noteValue to request's objectForKey:"notes"
            if not ((noteValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
            if (noteValue's |length|() as integer) > 20000 then error number 7200
            set expectedNotes to noteValue as text
        end if
        set expectedTags to {}
        if keys contains "tags" then
            set tagValues to request's objectForKey:"tags"
            if not ((tagValues's isKindOfClass:(current application's NSArray)) as boolean) then error number 7200
            if (tagValues's |count|() as integer) > 25 then error number 7200
            set tagIndex to 0
            repeat (tagValues's |count|() as integer) times
                set tagValue to tagValues's objectAtIndex:tagIndex
                if not ((tagValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
                set end of expectedTags to tagValue as text
                set tagIndex to tagIndex + 1
            end repeat
        end if
        set expectedDeadline to missing value
        if keys contains "deadline" then
            set deadlineValue to request's objectForKey:"deadline"
            if not ((deadlineValue's isKindOfClass:(current application's NSString)) as boolean) then error number 7200
            set deadlineRange to deadlineValue's rangeOfString:"^[0-9]{4}-[0-9]{2}-[0-9]{2}$" options:1024
            if (|length| of deadlineRange) is not 10 then error number 7200
            set expectedDeadline to deadlineValue as text
        end if
        with timeout of 15 seconds
            tell application id "com.culturedcode.ThingsMac"
                considering case
                    set stage to "identity"
                    set directTask to to do id targetID
                    set directClass to class of directTask
                    set isProject to exists project id targetID
                    set appTasks to to dos whose id is targetID
                    set taskCount to count of appTasks
                    response's setObject:(my classCode(directClass)) forKey:"direct_class_code"
                    response's setObject:(directClass as text) forKey:"direct_class_name"
                    response's setObject:(directClass is to do) forKey:"literal_to_do_comparison"
                    response's setObject:isProject forKey:"same_id_project_exists"
                    response's setObject:taskCount forKey:"application_task_count"
                    my requireIndependentIdentity(directClass, id of directTask, targetID, taskCount, isProject)
                    set selectedTask to item 1 of appTasks
                    my requireIndependentIdentity(class of selectedTask, id of selectedTask, targetID, taskCount, isProject)
                    response's setObject:(id of selectedTask) forKey:"task_id"
                    response's setObject:true forKey:"task_id_matches"
                    response's setObject:true forKey:"supported_to_do_kind"
                    set stage to "content"
                    set titleMatches to my exactText((name of selectedTask) as text, expectedTitle)
                    set statusOpen to status of selectedTask is open
                    set actualNotes to (notes of selectedTask) as text
                    set notesEmpty to my exactText(actualNotes, "")
                    set notesMatch to my exactText(actualNotes, expectedNotes)
                    set actualTags to name of tags of selectedTask
                    set tagCount to count of actualTags
                    set tagsMatch to my exactTagSet(actualTags, expectedTags)
                    set actualDeadline to my independentDateText(due date of selectedTask)
                    set deadlineAbsent to actualDeadline is missing value
                    set deadlineMatch to my exactDeadline(actualDeadline, expectedDeadline)
                    set contentMatches to titleMatches and statusOpen and notesMatch and tagsMatch and deadlineMatch
                    response's setObject:notesMatch forKey:"notes_matches"
                    response's setObject:tagsMatch forKey:"tags_match"
                    response's setObject:deadlineMatch forKey:"deadline_matches"
                    response's setObject:titleMatches forKey:"title_matches"
                    response's setObject:statusOpen forKey:"status_open"
                    response's setObject:notesEmpty forKey:"notes_empty"
                    response's setObject:tagCount forKey:"tag_count"
                    response's setObject:deadlineAbsent forKey:"deadline_absent"
                    response's setObject:contentMatches forKey:"content_verified"
                    set stage to "destination_lookup"
                    if destinationKey is "project_id" then
                        set exactContainers to projects whose id is destinationID
                        if (count of exactContainers) is not 1 then error number 7201
                        set typedContainer to a reference to project id destinationID
                        if class of typedContainer is not project then error number 7104
                    else
                        set exactContainers to areas whose id is destinationID
                        if (count of exactContainers) is not 1 then error number 7201
                        set typedContainer to a reference to area id destinationID
                        if class of typedContainer is not area then error number 7104
                    end if
                    if (id of typedContainer) is not destinationID then error number 7105
                    set stage to "placement"
                    set memberMatches to to dos of typedContainer whose id is targetID
                    set memberCount to count of memberMatches
                    set directAreaCount to 0
                    if destinationKey is "project_id" then
                        response's setObject:memberCount forKey:"project_matches"
                    else
                        response's setObject:memberCount forKey:"area_collection_matches"
                    end if
                    repeat with candidate in memberMatches
                        set memberTask to contents of candidate
                        my requireIndependentIdentity(class of memberTask, id of memberTask, targetID, taskCount, isProject)
                        if destinationKey is "project_id" then
                            response's setObject:(my classCode(class of memberTask)) forKey:"project_collection_class_code"
                            response's setObject:((class of memberTask) as text) forKey:"project_collection_class_name"
                        else if project of memberTask is missing value then
                            set memberArea to area of memberTask
                            if memberArea is not missing value then
                                if (id of memberArea) is destinationID then set directAreaCount to directAreaCount + 1
                            end if
                            response's setObject:(my classCode(class of memberTask)) forKey:"area_collection_class_code"
                        end if
                    end repeat
                    set directProject to project of selectedTask
                    set actualProjectID to missing value
                    if directProject is not missing value then set actualProjectID to id of directProject
                    if destinationKey is "project_id" then
                        response's setObject:(actualProjectID is destinationID) forKey:"direct_project_matches"
                    else
                        set directArea to area of selectedTask
                        set actualAreaID to missing value
                        if directArea is not missing value then set actualAreaID to id of directArea
                        response's setObject:(actualAreaID is destinationID) forKey:"direct_area_matches"
                        response's setObject:(actualProjectID is missing value) forKey:"project_parent_absent"
                        response's setObject:directAreaCount forKey:"area_matches"
                    end if
                    set inboxLists to lists whose name is "Inbox"
                    if (count of inboxLists) is not 1 then error number 7110
                    set inboxList to item 1 of inboxLists
                    set inboxCount to count of (to dos of inboxList whose id is targetID)
                    response's setObject:inboxCount forKey:"inbox_matches"
                    if destinationKey is "project_id" then
                        my requireIndependentPlacement(actualProjectID, destinationID, memberCount, inboxCount)
                    else
                        my requireIndependentAreaPlacement(actualAreaID, destinationID, actualProjectID, directAreaCount, inboxCount)
                    end if
                    response's setObject:true forKey:"destination_verified"
                    set stage to "content"
                    if not contentMatches then error number 7204
                end considering
            end tell
        end timeout
        response's setObject:true forKey:"verified"
    on error number codeValue
        response's setObject:codeValue forKey:"error_number"
        response's setObject:stage forKey:"verification_stage"
    end try
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:response options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
