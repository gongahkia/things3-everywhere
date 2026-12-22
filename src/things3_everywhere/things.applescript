use framework "Foundation"
use scripting additions

-- Fixed executable source. All task content arrives as JSON on stdin.
-- No eval, run script, do shell script, URL dispatch, or database access.
on jsonText(value)
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:value options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end jsonText

on calendarDate(value)
    set d to current date
    set day of d to 1
    set year of d to (text 1 thru 4 of value) as integer
    set month of d to (text 6 thru 7 of value) as integer
    set day of d to (text 9 thru 10 of value) as integer
    set time of d to 12 * hours
    return d
end calendarDate

on dateText(d)
    if d is missing value then return current application's NSNull's |null|()
    set yy to (year of d as integer) as text
    set mm to text -2 thru -1 of ("0" & ((month of d as integer) as text))
    set dd to text -2 thru -1 of ("0" & ((day of d as integer) as text))
    return (text -4 thru -1 of ("0000" & yy)) & "-" & mm & "-" & dd
end dateText

on dateTimeText(d)
    if d is missing value then return current application's NSNull's |null|()
    if class of d is not date then error number 7120
    set formatter to current application's NSDateFormatter's alloc()'s init()
    formatter's setLocale:(current application's NSLocale's localeWithLocaleIdentifier:"en_US_POSIX")
    formatter's setDateFormat:"yyyy-MM-dd'T'HH:mm:ssxxx"
    formatter's setTimeZone:(current application's NSTimeZone's localTimeZone())
    return (formatter's stringFromDate:d) as text
end dateTimeText

on activationRequested(request)
    set requested to request's objectForKey:"include_activation_date"
    if requested is missing value then return false
    return requested as boolean
end activationRequested

on schedulingTaskRow(t, includeNotes, includeActivation)
    -- public dictionary code keeps optional vocabulary out of default compilation.
    set row to my projectedTaskRow(t, includeNotes)
    if includeActivation then
        tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of t
        set end of row to my dateTimeText(observedActivation)
    end if
    return row
end schedulingTaskRow

on requireHandoffKind(itemClass, taskCount)
    if taskCount is not 1 then error number 7104
    -- dictionary class codes: to do (tstk), selected to do (tslt).
    if itemClass is not «class tstk» and itemClass is not «class tslt» then error number 7104
end requireHandoffKind

on requireHandoffMembership(activeCount, loggedCount, isProject)
    if isProject then error number 7104
    if activeCount > 1 or loggedCount > 1 then error number 7106
    if activeCount + loggedCount is 0 then error number 7104
end requireHandoffMembership

on requireCreationTagName(actualName, expectedName)
    set actualText to current application's NSString's stringWithString:actualName
    set expectedText to current application's NSString's stringWithString:expectedName
    set actualBytes to actualText's dataUsingEncoding:4
    set expectedBytes to expectedText's dataUsingEncoding:4
    if not ((actualBytes's isEqualToData:expectedBytes) as boolean) then error number 7102
end requireCreationTagName

on startListID(whenName)
    if whenName is "today" then return "TMTodayListSource"
    if whenName is "anytime" then return "TMNextListSource"
    if whenName is "someday" then return "TMSomedayListSource"
    error number 7103
end startListID

on validatedTagNames(requestedTags)
    set newTags to ""
    repeat with tagName in requestedTags
        set tagValue to tagName as text
        tell application id "com.culturedcode.ThingsMac"
            considering case
                set matchingTags to tags whose name is tagValue
                my requireCreationTag(count of matchingTags)
                my requireCreationTagName((name of item 1 of matchingTags) as text, tagValue)
            end considering
        end tell
        if newTags is not "" then set newTags to newTags & ", "
        set newTags to newTags & tagValue
    end repeat
    return newTags
end validatedTagNames

on directAreaMatch(actualAreaID, actualProjectID, expectedAreaID)
    if actualAreaID is missing value or actualProjectID is not missing value then return false
    considering case
        return actualAreaID is expectedAreaID
    end considering
end directAreaMatch

on taskRow(t)
    -- snapshots and creation verification always require complete notes.
    return my projectedTaskRow(t, true)
end taskRow

on taskNotesRequested(request)
    set requested to request's objectForKey:"include_notes"
    if requested is missing value then return true
    return requested as boolean
end taskNotesRequested

on projectedTaskRow(t, includeNotes)
    tell application id "com.culturedcode.ThingsMac"
        set itemID to id of t
        set itemTitle to name of t
        if includeNotes then set itemNotes to notes of t
        set itemStatus to status of t as text
        set itemTags to name of tags of t
        set itemDeadline to my dateText(due date of t)
    end tell
    if includeNotes then return {itemID, itemTitle, itemNotes, itemStatus, itemTags, itemDeadline}
    return {itemID, itemTitle, itemStatus, itemTags, itemDeadline}
end projectedTaskRow

on requireCreationMatch(matchCount)
    if matchCount is 0 then error number 7115
    if matchCount is not 1 then error number 7112
end requireCreationMatch

on requireCreationTag(matchCount)
    if matchCount is not 1 then error number 7102
end requireCreationTag

on requireCreationStatus(statusText)
    considering case
        if statusText is not "open" then error number 7116
    end considering
end requireCreationStatus

on requireBuiltinNames(allNames)
    if (count of allNames) > 32 then error number 7110
    considering case
        repeat with expectedName in {"Inbox", "Today", "Anytime", "Upcoming", "Someday", "Logbook"}
            set matchingCount to 0
            repeat with actualName in allNames
                if (contents of actualName) is (contents of expectedName) then set matchingCount to matchingCount + 1
            end repeat
            if matchingCount is not 1 then error number 7110
        end repeat
    end considering
end requireBuiltinNames

on builtinList(scopeName)
    if scopeName is not in {"Inbox", "Today", "Anytime", "Upcoming", "Someday", "Logbook"} then error number 7110
    tell application id "com.culturedcode.ThingsMac"
        -- vendor documents localized names, not language-independent list IDs.
        -- require all six documented English names, rather than guessing a locale.
        if (count of lists) > 32 then error number 7110
        my requireBuiltinNames(name of lists)
        set matches to lists whose name is scopeName
        return item 1 of matches
    end tell
end builtinList

on requireCollectionIdentity(collectionKind, itemClass, matchCount, actualID, expectedID)
    my requireCreationMatch(matchCount)
    if collectionKind is "project" then
        if itemClass is not «class tspt» then error number 7104
    else if collectionKind is "area" then
        if itemClass is not «class tsaa» then error number 7104
    else
        error number 7104
    end if
    considering case
        if actualID is not expectedID then error number 7105
    end considering
end requireCollectionIdentity

on scopedContainer(scope)
    set scopeKind to (scope's objectForKey:"kind") as text
    set scopeID to (scope's objectForKey:"id") as text
    tell application id "com.culturedcode.ThingsMac"
        considering case
            if scopeKind is "builtin" then
                set container to my builtinList(scopeID)
            else if scopeKind is "project" then
                set matches to projects whose id is scopeID
                if (count of matches) is 0 then
                    if (exists to do id scopeID) or (exists area id scopeID) then error number 7104
                    error number 7115
                end if
                my requireCreationMatch(count of matches)
                set container to item 1 of matches
                if class of container is not project then error number 7104
            else if scopeKind is "area" then
                set matches to areas whose id is scopeID
                if (count of matches) is 0 then
                    if (exists to do id scopeID) or (exists project id scopeID) then error number 7104
                    error number 7115
                end if
                my requireCreationMatch(count of matches)
                set container to item 1 of matches
                if class of container is not area then error number 7104
            else
                error number 7104
            end if
            if scopeKind is not "builtin" then my requireCollectionIdentity(scopeKind, class of container, count of matches, id of container, scopeID)
        end considering
        return container
    end tell
end scopedContainer

on creationDestination(request)
    set destination to request's objectForKey:"destination"
    set container to my scopedContainer(destination)
    set destinationKind to (destination's objectForKey:"kind") as text
    set destinationID to (destination's objectForKey:"id") as text
    if destinationKind is "builtin" and destinationID is not "Inbox" then error number 7104
    set resolved to current application's NSMutableDictionary's dictionary()
    resolved's setObject:destinationKind forKey:"kind"
    resolved's setObject:destinationID forKey:"id"
    resolved's setObject:"unknown" forKey:"recurrence"
    resolved's setObject:(current application's NSNull's |null|()) forKey:"status"
    tell application id "com.culturedcode.ThingsMac"
        resolved's setObject:(name of container) forKey:"name"
        if destinationKind is "project" then
            my requireCreationStatus(status of container as text)
            resolved's setObject:(status of container as text) forKey:"status"
        end if
    end tell
    return {container, resolved}
end creationDestination

on nullableID(value)
    if value is missing value then return current application's NSNull's |null|()
    tell application id "com.culturedcode.ThingsMac" to return id of value
end nullableID

on handoffTasks(targetID, allowLogbook)
    tell application id "com.culturedcode.ThingsMac"
        set targetTask to to do id targetID
        considering case
            if (id of targetTask) is not targetID then error number 7105
        end considering
        -- a to do id reference alone can wrap a project as selected to do.
        set isProject to exists project id targetID
        set activeTasks to to dos whose id is targetID
        set loggedTasks to {}
        if allowLogbook then
            tell list "Logbook"
                set loggedTasks to to dos whose id is targetID
            end tell
        end if
        my requireHandoffMembership(count of activeTasks, count of loggedTasks, isProject)
        set matchedTasks to activeTasks & loggedTasks
        repeat with candidate in matchedTasks
            set matchedTask to contents of candidate
            my requireHandoffKind(class of matchedTask, 1)
            considering case
                if (id of matchedTask) is not targetID then error number 7105
            end considering
        end repeat
    end tell
    return matchedTasks
end handoffTasks

on collectionDetails(request)
    set collectionKind to (request's objectForKey:"kind") as text
    set scope to current application's NSMutableDictionary's dictionary()
    scope's setObject:collectionKind forKey:"kind"
    scope's setObject:(request's objectForKey:"id") forKey:"id"
    set targetCollection to my scopedContainer(scope)
    return my containerDetails(targetCollection, collectionKind, request)
end collectionDetails

-- one exact logged project, which Things leaves out of its projects collection.
on closedProjectDetails(request)
    set targetID to (request's objectForKey:"id") as text
    tell application id "com.culturedcode.ThingsMac"
        set targetCollection to project id targetID
        if class of targetCollection is not project then error number 7104
        considering case
            if (id of targetCollection) is not targetID then error number 7105
        end considering
        if status of targetCollection is open then error number 7121
    end tell
    return my containerDetails(targetCollection, "project", request)
end closedProjectDetails

on containerDetails(targetCollection, collectionKind, request)
    set detail to current application's NSMutableDictionary's dictionary()
    detail's setObject:collectionKind forKey:"kind"
    tell application id "com.culturedcode.ThingsMac"
        detail's setObject:(id of targetCollection) forKey:"id"
        set itemName to name of targetCollection
        if (length of itemName) > 500 then error number 7113
        detail's setObject:itemName forKey:"name"
        if (count of tags of targetCollection) > 100 then error number 7113
        set observedTags to name of tags of targetCollection
        repeat with tagName in observedTags
            if (length of tagName) > 500 then error number 7113
        end repeat
        detail's setObject:observedTags forKey:"tags"
        if collectionKind is "project" then
            detail's setObject:(status of targetCollection as text) forKey:"status"
            detail's setObject:(my nullableID(area of targetCollection)) forKey:"area_id"
            detail's setObject:(my dateText(due date of targetCollection)) forKey:"deadline"
            if (request's objectForKey:"include_notes") as boolean then
                set itemNotes to notes of targetCollection
                if (length of itemNotes) > 20000 then error number 7113
                detail's setObject:itemNotes forKey:"notes"
            end if
        end if
    end tell
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:detail options:0 |error|:(missing value)
    if (encoded's |length|() as integer) > 200000 then error number 7113
    return detail
end containerDetails

on taskParent(t)
    set parentContext to current application's NSMutableDictionary's dictionary()
    set nullValue to current application's NSNull's |null|()
    tell application id "com.culturedcode.ThingsMac"
        set projectID to my nullableID(project of t)
        set areaID to nullValue
        -- only a task without a project can be directly in an area.
        if projectID is nullValue then set areaID to my nullableID(area of t)
    end tell
    parentContext's setObject:projectID forKey:"project_id"
    parentContext's setObject:areaID forKey:"area_id"
    return parentContext
end taskParent

on projectParent(p)
    set parentContext to current application's NSMutableDictionary's dictionary()
    tell application id "com.culturedcode.ThingsMac" to set areaID to my nullableID(area of p)
    parentContext's setObject:areaID forKey:"area_id"
    return parentContext
end projectParent

on batchTaskMatches(targetID)
    tell application id "com.culturedcode.ThingsMac"
        -- classify only absence and verified wrong kinds as item-local failures.
        if (exists project id targetID) or (exists area id targetID) then error number 7104
        if not (exists to do id targetID) then error number 7118
    end tell
    return my handoffTasks(targetID, true)
end batchTaskMatches

on checkedBatchRow(t, targetID, includeNotes)
    set row to my projectedTaskRow(t, includeNotes)
    considering case
        if item 1 of row is not targetID then error number 7105
    end considering
    if (length of item 2 of row) > 500 then error number 7113
    set tagsIndex to 4
    set notesBytes to 0
    if includeNotes then
        set tagsIndex to 5
        set taskNotes to item 3 of row
        if (length of taskNotes) > 20000 then error number 7113
        set notesData to (current application's NSString's stringWithString:taskNotes)'s dataUsingEncoding:4
        set notesBytes to notesData's |length|() as integer
    end if
    set taskTags to item tagsIndex of row
    if (count of taskTags) > 100 then error number 7113
    repeat with tagName in taskTags
        if (length of tagName) > 500 then error number 7113
    end repeat
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:row options:0 |error|:(missing value)
    if (encoded's |length|() as integer) > 200000 then error number 7113
    return {row, notesBytes}
end checkedBatchRow

on movementMembers(container, targetID)
    tell application id "com.culturedcode.ThingsMac"
        considering case
            set matches to to dos of container whose id is targetID
            if (count of matches) > 1 then error number 7106
            repeat with candidate in matches
                my requireHandoffKind(class of contents of candidate, 1)
                if (id of contents of candidate) is not targetID then error number 7105
            end repeat
        end considering
    end tell
    return matches
end movementMembers

on movementObservation(request, response)
    set targetID to (request's objectForKey:"id") as text
    set destination to request's objectForKey:"destination"
    set destinationID to (destination's objectForKey:"id") as text
    tell application id "com.culturedcode.ThingsMac"
        if exists area id targetID then error number 7104
        if exists area id destinationID then error number 7112
        -- genuine projects must not collide with an ordinary application task.
        if (count of (to dos whose id is destinationID)) is not 0 then error number 7112
        tell list "Logbook"
            if (count of (to dos whose id is targetID)) is not 0 then error number 7104
        end tell
    end tell
    set matches to my handoffTasks(targetID, false)
    set targetTask to item 1 of matches
    set checked to my checkedBatchRow(targetTask, targetID, true)
    set directParent to my taskParent(targetTask)
    set sourceProject to directParent's objectForKey:"project_id"
    set sourceArea to directParent's objectForKey:"area_id"
    set nullValue to current application's NSNull's |null|()
    if sourceProject is not nullValue or sourceArea is not nullValue then
        set sourceScope to current application's NSMutableDictionary's dictionary()
        if sourceProject is not nullValue then
            sourceScope's setObject:"project" forKey:"kind"
            sourceScope's setObject:sourceProject forKey:"id"
        else
            sourceScope's setObject:"area" forKey:"kind"
            sourceScope's setObject:sourceArea forKey:"id"
        end if
        set sourceContainer to my scopedContainer(sourceScope)
        set sourceMatches to my movementMembers(sourceContainer, targetID)
        if (count of sourceMatches) is not 1 then error number 7112
        set memberParent to my taskParent(item 1 of sourceMatches)
        if not ((directParent's isEqualToDictionary:memberParent) as boolean) then error number 7112
        set memberChecked to my checkedBatchRow(item 1 of sourceMatches, targetID, true)
        considering case
            if item 1 of memberChecked is not item 1 of checked then error number 7106
        end considering
    end if
    set destinationContainer to my scopedContainer(destination)
    set collectionRequest to current application's NSMutableDictionary's dictionaryWithDictionary:destination
    collectionRequest's setObject:false forKey:"include_notes"
    set destinationDetails to my collectionDetails(collectionRequest)
    set destinationMembers to my movementMembers(destinationContainer, targetID)
    repeat with memberTask in destinationMembers
        set memberParent to my taskParent(contents of memberTask)
        if not ((directParent's isEqualToDictionary:memberParent) as boolean) then error number 7112
        set memberChecked to my checkedBatchRow(contents of memberTask, targetID, true)
        considering case
            if item 1 of memberChecked is not item 1 of checked then error number 7106
        end considering
    end repeat
    response's setObject:"to do" forKey:"kind"
    response's setObject:(item 1 of checked) forKey:"row"
    response's setObject:directParent forKey:"parent_context"
    response's setObject:destinationDetails forKey:"collection"
    response's setObject:(count of destinationMembers) forKey:"destination_matches"
end movementObservation

on batchTaskEntry(targetID, includeNotes, includeParent, remainingNotesBytes, includeActivation)
    set entry to current application's NSMutableDictionary's dictionary()
    entry's setObject:targetID forKey:"id"
    try
        set matchedTasks to my batchTaskMatches(targetID)
    on error number errorNumber
        if errorNumber is not 7118 and errorNumber is not 7104 then error number errorNumber
        if errorNumber is 7118 then
            entry's setObject:"not_found" forKey:"outcome"
            entry's setObject:"NOT_FOUND" forKey:"error_code"
        else
            entry's setObject:"unsupported_kind" forKey:"outcome"
            entry's setObject:"ITEM_KIND_UNSUPPORTED" forKey:"error_code"
        end if
        return {entry, 0}
    end try
    -- typed active/logbook membership admits at most two records per ID.
    if not includeNotes and (count of matchedTasks) > 1 then error number 7106
    set targetTask to item 1 of matchedTasks
    set checked to my checkedBatchRow(targetTask, targetID, includeNotes)
    set firstRow to item 1 of checked
    if includeActivation then
        tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of targetTask
        set end of firstRow to my dateTimeText(observedActivation)
    end if
    set notesBytes to item 2 of checked
    if notesBytes > remainingNotesBytes then error number 7113
    if includeParent then set firstParent to my taskParent(targetTask)
    repeat with candidateIndex from 2 to count of matchedTasks
        set checked to my checkedBatchRow(item candidateIndex of matchedTasks, targetID, includeNotes)
        set notesBytes to notesBytes + item 2 of checked
        if notesBytes > remainingNotesBytes then error number 7113
        set otherRow to item 1 of checked
        if includeActivation then
            tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of item candidateIndex of matchedTasks
            set end of otherRow to my dateTimeText(observedActivation)
        end if
        considering case
            if otherRow is not firstRow then error number 7106
        end considering
        if includeParent then
            set otherParent to my taskParent(item candidateIndex of matchedTasks)
            if not ((firstParent's isEqualToDictionary:otherParent) as boolean) then error number 7106
        end if
    end repeat
    entry's setObject:"found" forKey:"outcome"
    entry's setObject:"to do" forKey:"kind"
    entry's setObject:firstRow forKey:"row"
    if includeParent then entry's setObject:firstParent forKey:"parent_context"
    return {entry, notesBytes}
end batchTaskEntry

on batchMembershipLists()
    tell application id "com.culturedcode.ThingsMac"
        considering case
            set trashLists to lists whose name is "Trash"
            if (count of trashLists) is not 1 then error number 7110
            return {my builtinList("Logbook"), item 1 of trashLists}
        end considering
    end tell
end batchMembershipLists

on batchMembership(targetID, membershipLists)
    set membership to current application's NSMutableDictionary's dictionary()
    tell application id "com.culturedcode.ThingsMac"
        considering case
            set scopeNames to {"application", "logbook", "trash"}
            set {logbookList, trashList} to membershipLists
            set matchesByScope to {(to dos whose id is targetID), (to dos of logbookList whose id is targetID), (to dos of trashList whose id is targetID)}
            repeat with scopeIndex from 1 to 3
                set hits to item scopeIndex of matchesByScope
                set scopeValue to "not_observed"
                if (count of hits) > 1 then error number 7106
                if (count of hits) is 1 then
                    if id of item 1 of hits is not targetID then error number 7105
                    set scopeValue to "present"
                end if
                membership's setObject:scopeValue forKey:(item scopeIndex of scopeNames)
            end repeat
        end considering
    end tell
    return membership
end batchMembership

on batchTasks(request)
    set requestedIDs to request's objectForKey:"ids"
    set itemCount to requestedIDs's |count|() as integer
    if itemCount < 1 or itemCount > 25 then error number 7103
    set includeNotes to (request's objectForKey:"include_notes") as boolean
    set includeParent to (request's objectForKey:"include_parent") as boolean
    set membershipRequested to request's objectForKey:"include_membership"
    if membershipRequested is not missing value and membershipRequested as boolean then set membershipLists to my batchMembershipLists()
    set entries to current application's NSMutableArray's array()
    set notesBytes to 0
    set responseBytes to 0
    repeat with requestedID in (requestedIDs as list)
        set checked to my batchTaskEntry(requestedID as text, includeNotes, includeParent, 524288 - notesBytes, my activationRequested(request))
        set entry to item 1 of checked
        if membershipRequested is not missing value and membershipRequested as boolean then
            entry's setObject:(my batchMembership(requestedID as text, membershipLists)) forKey:"membership"
        end if
        set notesBytes to notesBytes + item 2 of checked
        set encoded to current application's NSJSONSerialization's dataWithJSONObject:entry options:0 |error|:(missing value)
        if (encoded's |length|() as integer) > 200000 then error number 7113
        set responseBytes to responseBytes + (encoded's |length|() as integer) + 2
        if responseBytes > 1999900 then error number 7113
        entries's addObject:entry
    end repeat
    return entries
end batchTasks

on requireUIUnique(matchCount)
    if matchCount is not 1 then error number 7106
end requireUIUnique

on requireSelectionCount(itemCount)
    if itemCount < 0 or itemCount > 25 then error number 7113
end requireSelectionCount

on navigationTarget(request)
    set targetKind to (request's objectForKey:"kind") as text
    set targetID to (request's objectForKey:"id") as text
    if targetKind is "task" then
        set matches to my batchTaskMatches(targetID)
        my requireUIUnique(count of matches)
        return item 1 of matches
    else if targetKind is "project" or targetKind is "area" then
        return my scopedContainer(request)
    end if
    error number 7104
end navigationTarget

on selectedTasks(request)
    tell application id "com.culturedcode.ThingsMac"
        my requireSelectionCount(count of selected to dos)
        set selectedItems to selected to dos
    end tell
    my requireSelectionCount(count of selectedItems)
    set includeNotes to (request's objectForKey:"include_notes") as boolean
    set entries to current application's NSMutableArray's array()
    set seenIDs to current application's NSMutableSet's |set|()
    set notesBytes to 0
    set responseBytes to 0
    repeat with candidate in selectedItems
        set selectedTask to contents of candidate
        tell application id "com.culturedcode.ThingsMac"
            my requireHandoffKind(class of selectedTask, 1)
            set targetID to id of selectedTask
        end tell
        if targetID is missing value or (class of targetID is not text) then error number 7105
        if (seenIDs's containsObject:targetID) as boolean then error number 7106
        seenIDs's addObject:targetID
        -- selected references can wrap projects; require exact ordinary membership.
        set matches to my batchTaskMatches(targetID)
        my requireUIUnique(count of matches)
        set checked to my checkedBatchRow(item 1 of matches, targetID, includeNotes)
        set notesBytes to notesBytes + item 2 of checked
        if notesBytes > 524288 then error number 7113
        tell application id "com.culturedcode.ThingsMac"
            considering case
                if id of selectedTask is not targetID then error number 7105
            end considering
        end tell
        set entry to current application's NSMutableDictionary's dictionary()
        entry's setObject:targetID forKey:"id"
        entry's setObject:"found" forKey:"outcome"
        entry's setObject:"to do" forKey:"kind"
        entry's setObject:(item 1 of checked) forKey:"row"
        set encoded to current application's NSJSONSerialization's dataWithJSONObject:entry options:0 |error|:(missing value)
        if (encoded's |length|() as integer) > 200000 then error number 7113
        set responseBytes to responseBytes + (encoded's |length|() as integer) + 2
        if responseBytes > 1999900 then error number 7113
        entries's addObject:entry
    end repeat
    return entries
end selectedTasks

on projectTitleEquals(actualName, expectedName)
    set actualText to current application's NSString's stringWithString:actualName
    set expectedText to current application's NSString's stringWithString:expectedName
    return ((actualText's dataUsingEncoding:4)'s isEqualToData:(expectedText's dataUsingEncoding:4)) as boolean
end projectTitleEquals

on projectPreflight(request)
    set fields to request's objectForKey:"fields"
    set fieldKeys to (fields's allKeys()) as list
    set requestedTags to {}
    if fieldKeys contains "tags" then set requestedTags to (fields's objectForKey:"tags") as list
    set requestedTitle to (fields's objectForKey:"title") as text
    set loggedList to my builtinList("Logbook")
    set matchedIDs to {}
    set unclassifiedHistoryIDs to {}
    set titleBytes to 0
    tell application id "com.culturedcode.ThingsMac"
        -- bound native name candidates before reading individual properties.
        -- the byte comparison below still decides what counts as an exact match.
        set activeProjects to projects whose name is requestedTitle
        set loggedItems to to dos of loggedList whose name is requestedTitle
        if (count of activeProjects) + (count of loggedItems) > 500 then error number 7111
        repeat with candidate in activeProjects
            set candidateName to name of candidate
            set encodedName to (current application's NSString's stringWithString:candidateName)'s dataUsingEncoding:4
            set titleBytes to titleBytes + (encodedName's |length|() as integer)
            if titleBytes > 2000000 then error number 7113
            if my projectTitleEquals(candidateName, requestedTitle) then
                set candidateID to id of candidate
                my requireCollectionIdentity("project", class of candidate, 1, candidateID, candidateID)
                considering case
                    if matchedIDs does not contain candidateID then set end of matchedIDs to candidateID
                end considering
            end if
        end repeat
        repeat with candidate in loggedItems
            set candidateName to name of candidate
            set encodedName to (current application's NSString's stringWithString:candidateName)'s dataUsingEncoding:4
            set titleBytes to titleBytes + (encodedName's |length|() as integer)
            if titleBytes > 2000000 then error number 7113
            if my projectTitleEquals(candidateName, requestedTitle) then
                set candidateID to id of candidate
                if exists project id candidateID then
                    set typedProject to project id candidateID
                    set loggedMatches to to dos of loggedList whose id is candidateID
                    my requireCollectionIdentity("project", class of typedProject, count of loggedMatches, id of typedProject, candidateID)
                    considering case
                        if matchedIDs does not contain candidateID then set end of matchedIDs to candidateID
                    end considering
                else if class of candidate is not «class tstk» then
                    -- selected-to-do wrappers cannot disprove a logged project identity.
                    considering case
                        if unclassifiedHistoryIDs does not contain candidateID then set end of unclassifiedHistoryIDs to candidateID
                    end considering
                end if
            end if
        end repeat
        if fieldKeys contains "tags" then
            repeat with tagName in requestedTags
                set tagValue to tagName as text
                considering case
                    set matchingTags to tags whose name is tagValue
                    my requireCreationTag(count of matchingTags)
                    my requireCreationTagName((name of item 1 of matchingTags) as text, tagValue)
                end considering
            end repeat
        end if
    end tell
    set projectEvidence to current application's NSMutableDictionary's dictionary()
    projectEvidence's setObject:(count of matchedIDs) forKey:"exact_name_matches"
    projectEvidence's setObject:(count of unclassifiedHistoryIDs) forKey:"unclassified_history_matches"
    projectEvidence's setObject:true forKey:"tags_verified"
    projectEvidence's setObject:"application_projects_and_logbook" forKey:"duplicate_scope"
    projectEvidence's setObject:(current application's NSNull's |null|()) forKey:"area"
    set areaID to request's objectForKey:"area_id"
    if areaID is not missing value then
        set areaScope to current application's NSMutableDictionary's dictionary()
        areaScope's setObject:"area" forKey:"kind"
        areaScope's setObject:areaID forKey:"id"
        set targetArea to my scopedContainer(areaScope)
        set areaRecord to current application's NSMutableDictionary's dictionaryWithDictionary:areaScope
        tell application id "com.culturedcode.ThingsMac"
            set areaName to name of targetArea
            if (length of areaName) > 500 then error number 7113
            areaRecord's setObject:areaName forKey:"name"
        end tell
        areaRecord's setObject:"tsaa" forKey:"class_code"
        areaRecord's setObject:1 forKey:"typed_matches"
        areaRecord's setObject:"application_areas" forKey:"membership"
        projectEvidence's setObject:areaRecord forKey:"area"
    end if
    return projectEvidence
end projectPreflight

on projectAreaMembership(areaID, targetID)
    set scope to current application's NSMutableDictionary's dictionary()
    scope's setObject:"area" forKey:"kind"
    scope's setObject:areaID forKey:"id"
    set targetArea to my scopedContainer(scope)
    set seenIDs to current application's NSMutableSet's |set|()
    set memberCount to 0
    tell application id "com.culturedcode.ThingsMac"
        if (count of projects) > 500 then error number 7113
        set candidates to projects
        if (count of candidates) > 500 then error number 7113
        repeat with candidate in candidates
            set memberProject to contents of candidate
            set memberID to id of memberProject
            my requireCollectionIdentity("project", class of memberProject, 1, memberID, memberID)
            if (seenIDs's containsObject:memberID) as boolean then error number 7106
            seenIDs's addObject:memberID
            set memberArea to area of memberProject
            if memberArea is not missing value then
                if class of memberArea is not «class tsaa» then error number 7104
                if my projectTitleEquals(id of memberArea, areaID) and my projectTitleEquals(memberID, targetID) then
                    set memberCount to memberCount + 1
                end if
            end if
        end repeat
    end tell
    -- area has no projects element; re-resolve the typed area after the reverse scan.
    set targetArea to my scopedContainer(scope)
    set evidence to current application's NSMutableDictionary's dictionary()
    evidence's setObject:areaID forKey:"id"
    evidence's setObject:"tsaa" forKey:"class_code"
    evidence's setObject:1 forKey:"typed_matches"
    evidence's setObject:memberCount forKey:"project_matches"
    evidence's setObject:"application_projects_direct_area_scan" forKey:"source"
    return evidence
end projectAreaMembership

on inspectProject(request, response)
    set targetID to (request's objectForKey:"id") as text
    set scope to current application's NSMutableDictionary's dictionary()
    scope's setObject:"project" forKey:"kind"
    scope's setObject:targetID forKey:"id"
    scope's setObject:true forKey:"include_notes"
    set targetProject to my scopedContainer(scope)
    tell application id "com.culturedcode.ThingsMac"
        set exactProjects to projects whose id is targetID
        my requireCollectionIdentity("project", class of targetProject, count of exactProjects, id of targetProject, targetID)
        set childCount to count of to dos of targetProject
    end tell
    response's setObject:(my collectionDetails(scope)) forKey:"collection"
    response's setObject:(count of exactProjects) forKey:"typed_matches"
    response's setObject:"tspt" forKey:"class_code"
    response's setObject:childCount forKey:"child_count"
    set areaID to request's objectForKey:"area_id"
    if areaID is not missing value then response's setObject:(my projectAreaMembership(areaID as text, targetID)) forKey:"area_membership"
end inspectProject

on run
    set writeStarted to false
    set uiStarted to false
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        set operation to (request's objectForKey:"operation") as text
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:true forKey:"ok"
        with timeout of 15 seconds
            if operation is "prepare_show" or operation is "show_item" or operation is "selected_tasks" then
                -- a context read/preview must not launch Things or open a window.
                if not (application id "com.culturedcode.ThingsMac" is running) then error number -600
                if operation is "selected_tasks" then
                    response's setObject:(my selectedTasks(request)) forKey:"results"
                else
                    set expectedExecution to "preview"
                    if operation is "show_item" then set expectedExecution to "show"
                    if ((request's objectForKey:"execution") as text) is not expectedExecution then error number 7103
                    set targetItem to my navigationTarget(request)
                    if operation is "show_item" then
                        -- explicit user intent is required by the caller; no write gate or retry.
                        set uiStarted to true
                        tell application id "com.culturedcode.ThingsMac" to show targetItem
                    end if
                    response's setObject:(request's objectForKey:"kind") forKey:"kind"
                    response's setObject:(request's objectForKey:"id") forKey:"id"
                    response's setObject:uiStarted forKey:"shown"
                end if
            else if operation is "create" or operation is "prepare_creation" then
                if operation is "create" then
                    set optIn to (current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES")
                    if optIn is missing value then error number 7101
                    if (optIn as text) is not "true" then error number 7101
                    if ((request's objectForKey:"execution") as text) is not "execute" then error number 7101
                    set writeDestination to request's objectForKey:"destination"
                    if ((writeDestination's objectForKey:"kind") as text) is not "builtin" then error number 7202
                    if ((writeDestination's objectForKey:"id") as text) is not "Inbox" then error number 7202
                end if
                set destinationResult to my creationDestination(request)
                set creationContainer to item 1 of destinationResult
                response's setObject:(item 2 of destinationResult) forKey:"destination"
                set fields to request's objectForKey:"fields"
                set fieldKeys to (fields's allKeys()) as list
                set newTitle to (fields's objectForKey:"title") as text
                set newNotes to ""
                if fieldKeys contains "notes" then set newNotes to (fields's objectForKey:"notes") as text
                set newTags to ""
                if fieldKeys contains "tags" then
                    set newTags to my validatedTagNames((fields's objectForKey:"tags") as list)
                end if
                if fieldKeys contains "deadline" then set newDeadline to my calendarDate((fields's objectForKey:"deadline") as text)
                if operation is "create" then
                    -- re-resolve immediately before the one make; sequential events are not atomic.
                    set destinationResult to my creationDestination(request)
                    set creationContainer to item 1 of destinationResult
                    -- explicitly select the destination's to-do collection for insertion.
                    set writeStarted to true
                    tell application id "com.culturedcode.ThingsMac"
                        if fieldKeys contains "deadline" then
                            set createdTask to make new to do with properties {name:newTitle, notes:newNotes, tag names:newTags, due date:newDeadline} at beginning of to dos of creationContainer
                        else
                            set createdTask to make new to do with properties {name:newTitle, notes:newNotes, tag names:newTags} at beginning of to dos of creationContainer
                        end if
                        set createdID to id of createdTask
                    end tell
                    response's setObject:createdID forKey:"id"
                end if
            else if operation is "inspect_creation" then
                set targetID to (request's objectForKey:"id") as text
                set matchedTasks to my handoffTasks(targetID, false)
                set targetTask to item 1 of matchedTasks
                response's setObject:"to do" forKey:"kind"
                response's setObject:(my taskRow(targetTask)) forKey:"row"
                set placement to current application's NSMutableDictionary's dictionary()
                try
                    tell application id "com.culturedcode.ThingsMac"
                        placement's setObject:(my nullableID(project of targetTask)) forKey:"project_id"
                        placement's setObject:(my nullableID(area of targetTask)) forKey:"area_id"
                        set inboxContainer to my builtinList("Inbox")
                        considering case
                            set inboxMatches to to dos of inboxContainer whose id is targetID
                        end considering
                        placement's setObject:(count of inboxMatches) forKey:"inbox_matches"
                        placement's setObject:((count of inboxMatches) is 1) forKey:"inbox"
                        set requestedDestination to request's objectForKey:"destination"
                        if requestedDestination is not missing value then
                            if ((requestedDestination's objectForKey:"kind") as text) is "project" then
                                set requestedProjectID to (requestedDestination's objectForKey:"id") as text
                                set requestedContainer to my scopedContainer(requestedDestination)
                                considering case
                                    set projectMatches to to dos of requestedContainer whose id is targetID
                                end considering
                                placement's setObject:(count of projectMatches) forKey:"project_matches"
                            else if ((requestedDestination's objectForKey:"kind") as text) is "area" then
                                set requestedAreaID to (requestedDestination's objectForKey:"id") as text
                                set requestedContainer to my scopedContainer(requestedDestination)
                                considering case
                                    set areaMatches to to dos of requestedContainer whose id is targetID
                                end considering
                                placement's setObject:(count of areaMatches) forKey:"area_collection_matches"
                                set directMatches to 0
                                repeat with candidate in areaMatches
                                    set areaTask to contents of candidate
                                    set parentArea to area of areaTask
                                    set parentProject to project of areaTask
                                    set parentAreaID to missing value
                                    set parentProjectID to missing value
                                    if parentArea is not missing value then set parentAreaID to id of parentArea
                                    if parentProject is not missing value then set parentProjectID to id of parentProject
                                    if my directAreaMatch(parentAreaID, parentProjectID, requestedAreaID) then set directMatches to directMatches + 1
                                end repeat
                                placement's setObject:directMatches forKey:"area_matches"
                            end if
                        end if
                    end tell
                on error number placementCode
                    -- keep fetched content usable; missing placement keys remain unavailable.
                    response's setObject:placementCode forKey:"placement_error_number"
                end try
                response's setObject:placement forKey:"placement"
            else if operation is "mutate_existing" then
                set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                if permission is missing value or (permission as text) is not "true" then error number 7101
                if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                set targetID to (request's objectForKey:"id") as text
                set expectedStatus to (request's objectForKey:"status") as text
                set expectedParent to request's objectForKey:"parent_context"
                set changeFields to request's objectForKey:"fields"
                set fieldKeys to changeFields's allKeys() as list
                if (count of fieldKeys) is not 1 then error number 7103
                set changeName to item 1 of fieldKeys as text
                if changeName is not in {"title", "notes", "tags", "deadline", "when", "status", "project_id", "destination", "area_id"} then error number 7103
                set newValue to changeFields's objectForKey:changeName
                if changeName is "tags" then set replacementTags to my validatedTagNames((changeFields's objectForKey:"tags") as list)
                if changeName is "destination" then
                    set destinationKind to (newValue's objectForKey:"kind") as text
                    set destinationID to (newValue's objectForKey:"id") as text
                    if destinationKind is not "builtin" or destinationID is not "Inbox" then error number 7103
                end if
                set matches to my batchTaskMatches(targetID)
                set targetTask to item 1 of matches
                set actualParent to my taskParent(targetTask)
                if not ((actualParent's isEqualToDictionary:expectedParent) as boolean) then error number 7121
                tell application id "com.culturedcode.ThingsMac"
                    considering case
                        if (id of targetTask) is not targetID or (status of targetTask as text) is not expectedStatus then error number 7121
                    end considering
                    if changeName is "status" then
                        set requestedStatus to newValue as text
                        if expectedStatus is "open" and requestedStatus is "completed" then
                            set writeStarted to true
                            set status of targetTask to completed
                        else if expectedStatus is "open" and requestedStatus is "canceled" then
                            set writeStarted to true
                            set status of targetTask to canceled
                        else if expectedStatus is in {"completed", "canceled"} and requestedStatus is "open" then
                            set writeStarted to true
                            set status of targetTask to open
                        else
                            error number 7103
                        end if
                    else
                        if expectedStatus is not "open" then error number 7121
                        if changeName is "title" then
                            set writeStarted to true
                            set name of targetTask to newValue as text
                        else if changeName is "notes" then
                            set writeStarted to true
                            set notes of targetTask to newValue as text
                        else if changeName is "tags" then
                            set writeStarted to true
                            set tag names of targetTask to replacementTags
                        else if changeName is "deadline" and newValue is current application's NSNull's |null|() then
                            set writeStarted to true
                            delete due date of targetTask
                        else if changeName is "deadline" then
                            set d to my calendarDate(newValue as text)
                            set writeStarted to true
                            set due date of targetTask to d
                        else if changeName is "when" and (newValue as text) is in {"today", "anytime", "someday"} then
                            set listID to my startListID(newValue as text)
                            set startList to list id listID
                            if id of startList is not listID then error number 7121
                            set writeStarted to true
                            move targetTask to startList
                        else if changeName is "when" then
                            set d to my calendarDate(newValue as text)
                            set time of d to 0
                            set writeStarted to true
                            schedule targetTask for d
                        else if changeName is "project_id" then
                            set destinationID to newValue as text
                            set originalProject to project of targetTask
                            if originalProject is missing value then
                                if (count of (to dos of list "Inbox" whose id is targetID)) is not 1 then error number 7121
                            else if status of originalProject is not open or area of originalProject is not missing value then
                                error number 7121
                            end if
                            set destinations to projects whose id is destinationID
                            if (count of destinations) is not 1 then error number 7121
                            set destinationProject to item 1 of destinations
                            considering case
                                if class of destinationProject is not project or id of destinationProject is not destinationID then error number 7121
                                if originalProject is not missing value and id of originalProject is destinationID then error number 7121
                            end considering
                            if status of destinationProject is not open or area of destinationProject is not missing value then error number 7121
                            set writeStarted to true
                            set project of targetTask to destinationProject
                        else if changeName is "destination" then
                            set inboxList to list "Inbox"
                            if id of inboxList is not "TMInboxListSource" then error number 7121
                            set originalProject to project of targetTask
                            if originalProject is not missing value then
                                if status of originalProject is not open or area of originalProject is not missing value then error number 7121
                                set writeStarted to true
                                move targetTask to inboxList
                            end if
                            if (count of (to dos of inboxList whose id is targetID)) is not 1 then error number 7121
                        else if changeName is "area_id" then
                            if project of targetTask is not missing value then error number 7121
                            if newValue is current application's NSNull's |null|() then
                                if area of targetTask is missing value then error number 7121
                                set writeStarted to true
                                delete area of targetTask
                            else
                                set destinationAreas to areas whose id is (newValue as text)
                                if (count of destinationAreas) is not 1 then error number 7121
                                set destinationArea to item 1 of destinationAreas
                                considering case
                                    if id of destinationArea is not (newValue as text) then error number 7121
                                end considering
                                set writeStarted to true
                                set area of targetTask to destinationArea
                            end if
                        end if
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "mutate_area" then
                -- renames or retags exactly one area; never moves or deletes anything.
                set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                if permission is missing value or (permission as text) is not "true" then error number 7101
                if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                set targetID to (request's objectForKey:"id") as text
                set changeFields to request's objectForKey:"fields"
                set fieldKeys to changeFields's allKeys() as list
                if (count of fieldKeys) is not 1 then error number 7103
                set changeName to item 1 of fieldKeys as text
                if changeName is not in {"title", "tags"} then error number 7103
                if changeName is "tags" then set replacementTags to my validatedTagNames((changeFields's objectForKey:"tags") as list)
                tell application id "com.culturedcode.ThingsMac"
                    set found to areas whose id is targetID
                    if (count of found) is 0 then error number 7118
                    if (count of found) is not 1 then error number 7121
                    set targetArea to item 1 of found
                    if class of targetArea is not area then error number 7104
                    considering case
                        if id of targetArea is not targetID then error number 7121
                    end considering
                    if changeName is "title" then
                        set writeStarted to true
                        set name of targetArea to (changeFields's objectForKey:"title") as text
                    else
                        set writeStarted to true
                        set tag names of targetArea to replacementTags
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "mutate_tag" then
                -- renames exactly one tag or puts it under another; never deletes or merges tags.
                set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                if permission is missing value or (permission as text) is not "true" then error number 7101
                if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                set targetID to (request's objectForKey:"id") as text
                set changeFields to request's objectForKey:"fields"
                set fieldKeys to changeFields's allKeys() as list
                if (count of fieldKeys) is not 1 then error number 7103
                set changeName to item 1 of fieldKeys as text
                if changeName is not in {"title", "parent_id"} then error number 7103
                set newValue to (changeFields's objectForKey:changeName) as text
                tell application id "com.culturedcode.ThingsMac"
                    set found to tags whose id is targetID
                    if (count of found) is 0 then error number 7118
                    if (count of found) is not 1 then error number 7121
                    set targetTag to item 1 of found
                    if class of targetTag is not tag then error number 7104
                    considering case
                        if id of targetTag is not targetID then error number 7121
                    end considering
                    if changeName is "title" then
                        set writeStarted to true
                        set name of targetTag to newValue
                    else
                        set parents to tags whose id is newValue
                        if (count of parents) is not 1 then error number 7121
                        set newParent to item 1 of parents
                        considering case
                            if id of newParent is not newValue then error number 7121
                        end considering
                        set writeStarted to true
                        set parent tag of targetTag to newParent
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "mutate_project" then
                -- changes exactly one field of one exact project; never touches its tasks directly.
                set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                if permission is missing value or (permission as text) is not "true" then error number 7101
                if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                set targetID to (request's objectForKey:"id") as text
                set expectedStatus to (request's objectForKey:"status") as text
                set expectedParent to request's objectForKey:"parent_context"
                set changeFields to request's objectForKey:"fields"
                set fieldKeys to changeFields's allKeys() as list
                if (count of fieldKeys) is not 1 then error number 7103
                set changeName to item 1 of fieldKeys as text
                if changeName is not in {"title", "notes", "tags", "deadline", "when", "status", "area_id"} then error number 7103
                set newValue to changeFields's objectForKey:changeName
                if changeName is "tags" then set replacementTags to my validatedTagNames((changeFields's objectForKey:"tags") as list)
                tell application id "com.culturedcode.ThingsMac"
                    set found to projects whose id is targetID
                    if (count of found) is 0 and expectedStatus is not "open" then
                        -- logged projects are left out of the collection; use the exact reference.
                        try
                            set found to {project id targetID}
                        on error
                            error number 7118
                        end try
                    end if
                    if (count of found) is 0 then error number 7118
                    if (count of found) is not 1 then error number 7121
                    set targetItem to item 1 of found
                    if class of targetItem is not project then error number 7104
                end tell
                set actualParent to my projectParent(targetItem)
                if not ((actualParent's isEqualToDictionary:expectedParent) as boolean) then error number 7121
                tell application id "com.culturedcode.ThingsMac"
                    considering case
                        if (id of targetItem) is not targetID or (status of targetItem as text) is not expectedStatus then error number 7121
                    end considering
                    if changeName is "status" then
                        set requestedStatus to newValue as text
                        if expectedStatus is "open" and requestedStatus is "completed" then
                            set writeStarted to true
                            set status of targetItem to completed
                        else if expectedStatus is "open" and requestedStatus is "canceled" then
                            set writeStarted to true
                            set status of targetItem to canceled
                        else if expectedStatus is in {"completed", "canceled"} and requestedStatus is "open" then
                            set writeStarted to true
                            set status of targetItem to open
                        else
                            error number 7103
                        end if
                    else
                        if expectedStatus is not "open" then error number 7121
                        if changeName is "title" then
                            set writeStarted to true
                            set name of targetItem to newValue as text
                        else if changeName is "notes" then
                            set writeStarted to true
                            set notes of targetItem to newValue as text
                        else if changeName is "tags" then
                            set writeStarted to true
                            set tag names of targetItem to replacementTags
                        else if changeName is "deadline" and newValue is current application's NSNull's |null|() then
                            set writeStarted to true
                            delete due date of targetItem
                        else if changeName is "deadline" then
                            set d to my calendarDate(newValue as text)
                            set writeStarted to true
                            set due date of targetItem to d
                        else if changeName is "when" and (newValue as text) is in {"today", "anytime", "someday"} then
                            set listID to my startListID(newValue as text)
                            set startList to list id listID
                            if id of startList is not listID then error number 7121
                            set writeStarted to true
                            move targetItem to startList
                        else if changeName is "when" then
                            set d to my calendarDate(newValue as text)
                            set time of d to 0
                            set writeStarted to true
                            schedule targetItem for d
                        else if changeName is "area_id" and newValue is current application's NSNull's |null|() then
                            if area of targetItem is missing value then error number 7121
                            set writeStarted to true
                            delete area of targetItem
                        else if changeName is "area_id" then
                            set destinationAreas to areas whose id is (newValue as text)
                            if (count of destinationAreas) is not 1 then error number 7121
                            set destinationArea to item 1 of destinationAreas
                            considering case
                                if id of destinationArea is not (newValue as text) then error number 7121
                            end considering
                            set writeStarted to true
                            set area of targetItem to destinationArea
                        else
                            error number 7103
                        end if
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "delete_existing" then
                -- moves exactly one task or project to Things' Trash (recoverable with Put Back).
                -- never empties the Trash.
                set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                if permission is missing value or (permission as text) is not "true" then error number 7101
                if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                set targetID to (request's objectForKey:"id") as text
                set targetKind to (request's objectForKey:"kind") as text
                set expectedStatus to (request's objectForKey:"status") as text
                set expectedParent to request's objectForKey:"parent_context"
                if targetKind is "task" then
                    set matches to my batchTaskMatches(targetID)
                    if (count of matches) is not 1 then error number 7121
                    set targetItem to item 1 of matches
                    tell application id "com.culturedcode.ThingsMac"
                        -- logged tasks are left out of the collection; use the exact reference.
                        if expectedStatus is not "open" and (count of (to dos whose id is targetID)) is 0 then set targetItem to to do id targetID
                    end tell
                    set actualParent to my taskParent(targetItem)
                else if targetKind is "project" then
                    tell application id "com.culturedcode.ThingsMac"
                        set found to projects whose id is targetID
                        if (count of found) is 0 and expectedStatus is not "open" then
                            -- logged projects are left out of the collection; use the exact reference.
                            try
                                set found to {project id targetID}
                            on error
                                error number 7118
                            end try
                        end if
                        if (count of found) is 0 then error number 7118
                        if (count of found) is not 1 then error number 7121
                        set targetItem to item 1 of found
                        if class of targetItem is not project then error number 7104
                    end tell
                    set actualParent to my projectParent(targetItem)
                else
                    error number 7103
                end if
                if not ((actualParent's isEqualToDictionary:expectedParent) as boolean) then error number 7121
                tell application id "com.culturedcode.ThingsMac"
                    considering case
                        if (id of targetItem) is not targetID or (status of targetItem as text) is not expectedStatus then error number 7121
                    end considering
                    if expectedStatus is "open" then
                        set writeStarted to true
                        delete targetItem
                    else
                        -- Things' delete command refuses completed and canceled items (-1728); moving them to Trash works.
                        set trashList to list id "TMTrashListSource"
                        if id of trashList is not "TMTrashListSource" then error number 7121
                        set writeStarted to true
                        move targetItem to trashList
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "inspect_trash" or operation is "restore_existing" then
                -- finds exactly one item directly in Things' Trash; restore moves it to one fixed list or date.
                set restoring to operation is "restore_existing"
                if restoring then
                    set permission to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
                    if permission is missing value or (permission as text) is not "true" then error number 7101
                    if (request's objectForKey:"execution") as text is not "execute" then error number 7101
                end if
                set targetID to (request's objectForKey:"id") as text
                set targetKind to (request's objectForKey:"kind") as text
                if targetKind is not "task" and targetKind is not "project" then error number 7103
                tell application id "com.culturedcode.ThingsMac"
                    set found to to dos of list "Trash" whose id is targetID
                    if (count of found) is 0 then error number 7118
                    if (count of found) is not 1 then error number 7106
                    set targetItem to item 1 of found
                    if (targetKind is "project") is not (class of targetItem is project) then error number 7104
                    considering case
                        if (id of targetItem) is not targetID then error number 7105
                    end considering
                    if restoring then
                        set destination to (request's objectForKey:"list") as text
                        if targetKind is "project" and destination is "Inbox" then error number 7103
                        if destination is in {"Inbox", "Anytime", "Someday", "Today"} then
                            set writeStarted to true
                            move targetItem to list destination
                        else
                            -- scheduling a trashed item puts it back with that start date, in one step.
                            set d to my calendarDate(destination)
                            set writeStarted to true
                            schedule targetItem for d
                        end if
                    else
                        response's setObject:(name of targetItem) forKey:"name"
                    end if
                end tell
                response's setObject:targetID forKey:"id"
            else if operation is "inspect_move" then
                my movementObservation(request, response)
            else if operation is "inspect_task" or operation is "show_task" or operation is "verify_task" then
                set targetID to (request's objectForKey:"id") as text
                set matchedTasks to my handoffTasks(targetID, operation is "verify_task")
                set targetTask to item 1 of matchedTasks
                if operation is "show_task" then
                    tell application id "com.culturedcode.ThingsMac"
                        show targetTask
                        activate
                    end tell
                end if
                response's setObject:"to do" forKey:"kind"
                response's setObject:targetID forKey:"id"
                if operation is "inspect_task" then response's setObject:(my taskRow(targetTask)) forKey:"row"
                if operation is "verify_task" then
                    set rows to current application's NSMutableArray's array()
                    repeat with candidate in matchedTasks
                        rows's addObject:(my taskRow(contents of candidate))
                    end repeat
                    response's setObject:rows forKey:"rows"
                end if
            else if operation is "get_tasks" then
                if (raw's |length|() as integer) > 8192 then error number 7103
                response's setObject:(my batchTasks(request)) forKey:"results"
            else if operation is "prepare_project" then
                if (raw's |length|() as integer) > 100000 then error number 7113
                response's setObject:(my projectPreflight(request)) forKey:"preflight"
            else if operation is "inspect_project" then
                my inspectProject(request, response)
            else if operation is "get_collection" then
                response's setObject:(my collectionDetails(request)) forKey:"collection"
            else if operation is "get_closed_project" then
                response's setObject:(my closedProjectDetails(request)) forKey:"collection"
            else if operation is "get" or operation is "get_task_parent" then
                set targetID to (request's objectForKey:"id") as text
                tell application id "com.culturedcode.ThingsMac"
                    if not (exists to do id targetID) then error number 7118
                end tell
                set matchedTasks to my handoffTasks(targetID, true)
                set targetTask to item 1 of matchedTasks
                set includeNotes to my taskNotesRequested(request)
                -- a projected row cannot establish full equality of duplicate records.
                if not includeNotes and (count of matchedTasks) > 1 then error number 7106
                set firstRow to my schedulingTaskRow(targetTask, includeNotes, my activationRequested(request))
                repeat with candidateIndex from 2 to count of matchedTasks
                    considering case
                        if my schedulingTaskRow(item candidateIndex of matchedTasks, includeNotes, my activationRequested(request)) is not firstRow then error number 7106
                    end considering
                end repeat
                response's setObject:firstRow forKey:"row"
                if operation is "get_task_parent" then
                    set firstParent to my taskParent(targetTask)
                    repeat with candidateIndex from 2 to count of matchedTasks
                        set otherParent to my taskParent(item candidateIndex of matchedTasks)
                        if not ((firstParent's isEqualToDictionary:otherParent) as boolean) then error number 7106
                    end repeat
                    response's setObject:firstParent forKey:"parent_context"
                end if
            else
                set includeNotes to my taskNotesRequested(request)
                set resultLimit to (request's objectForKey:"limit") as integer
                if resultLimit < 1 or resultLimit > 100 then error number 7103
                tell application id "com.culturedcode.ThingsMac"
                    if operation is "today" then
                        set candidates to to dos of list "Today"
                    else if operation is "inbox" then
                        set candidates to to dos of list "Inbox"
                    else if operation is "search" then
                        set queryText to (request's objectForKey:"query") as text
                        set candidates to to dos whose name contains queryText and status is open
                    else
                        error number 7103
                    end if
                end tell
                set rows to current application's NSMutableArray's array()
                set returnedCount to 0
                repeat with candidate in candidates
                    if returnedCount is resultLimit then exit repeat
                    rows's addObject:(my projectedTaskRow(candidate, includeNotes))
                    set returnedCount to returnedCount + 1
                end repeat
                response's setObject:rows forKey:"rows"
                response's setObject:((count of candidates) > resultLimit) forKey:"has_more"
            end if
        end timeout
        return my jsonText(response)
    on error number errorNumber
        -- Do not return error text: Things may embed personal content in it.
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:false forKey:"ok"
        response's setObject:errorNumber forKey:"error_number"
        response's setObject:writeStarted forKey:"write_started"
        response's setObject:uiStarted forKey:"ui_started"
        return my jsonText(response)
    end try
end run
