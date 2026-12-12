use framework "Foundation"
use scripting additions

-- fixed read-only operations; all selectors arrive as JSON data.
on jsonText(value)
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:value options:0 |error|:(missing value)
    if (encoded's |length|() as integer) > 4000000 then error number 7111
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end jsonText

on nullableID(value)
    if value is missing value then return current application's NSNull's |null|()
    tell application id "com.culturedcode.ThingsMac" to return id of value
end nullableID

on dateText(d)
    if d is missing value then return current application's NSNull's |null|()
    set yy to (year of d as integer) as text
    set mm to text -2 thru -1 of ("0" & ((month of d as integer) as text))
    set dd to text -2 thru -1 of ("0" & ((day of d as integer) as text))
    return (text -4 thru -1 of ("0000" & yy)) & "-" & mm & "-" & dd
end dateText

on dateTimeText(d)
    if d is missing value then return current application's NSNull's |null|()
    set formatter to current application's NSDateFormatter's alloc()'s init()
    formatter's setLocale:(current application's NSLocale's localeWithLocaleIdentifier:"en_US_POSIX")
    formatter's setDateFormat:"yyyy-MM-dd'T'HH:mm:ssxxx"
    formatter's setTimeZone:(current application's NSTimeZone's localTimeZone())
    return (formatter's stringFromDate:d) as text
end dateTimeText

on activationDateText(d)
    if d is not missing value and class of d is not date then error number 7120
    return my dateTimeText(d)
end activationDateText

on localBoundary(s, calendar)
    -- construct each local midnight independently; never add a fixed day duration.
    set parts to current application's NSDateComponents's alloc()'s init()
    parts's setYear:((text 1 thru 4 of s) as integer)
    parts's setMonth:((text 6 thru 7 of s) as integer)
    parts's setDay:((text 9 thru 10 of s) as integer)
    parts's setHour:0
    parts's setMinute:0
    parts's setSecond:0
    set boundary to calendar's dateFromComponents:parts
    if boundary is missing value then error number 7119
    return boundary as date
end localBoundary

on bounded(candidates)
    if (count of candidates) > 500 then error number 7111
    return candidates
end bounded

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

on taskCandidate(itemClass, isProject)
    if isProject then return false
    if itemClass is not «class tstk» and itemClass is not «class tslt» then error number 7104
    return true
end taskCandidate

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
                if (count of matches) is not 1 then error number 7112
                set container to item 1 of matches
                if class of container is not project then error number 7104
            else if scopeKind is "area" then
                set matches to areas whose id is scopeID
                if (count of matches) is 0 then
                    if (exists to do id scopeID) or (exists project id scopeID) then error number 7104
                    error number 7115
                end if
                if (count of matches) is not 1 then error number 7112
                set container to item 1 of matches
                if class of container is not area then error number 7104
            else
                error number 7104
            end if
            if scopeKind is not "builtin" and (id of container) is not scopeID then error number 7105
        end considering
        return container
    end tell
end scopedContainer

on taskReferences(container, history, projectID)
    if history is not missing value then
        set lifecycleWindow to history's objectForKey:"window"
        if lifecycleWindow is not (current application's NSNull's |null|()) then
            set localCalendar to current application's NSCalendar's calendarWithIdentifier:(current application's NSCalendarIdentifierGregorian)
            set lowerDate to my localBoundary((lifecycleWindow's objectForKey:"from") as text, localCalendar)
            set upperDate to my localBoundary((lifecycleWindow's objectForKey:"before") as text, localCalendar)
            set requestedStatus to (lifecycleWindow's objectForKey:"status") as text
            tell application id "com.culturedcode.ThingsMac"
                if requestedStatus is "completed" then
                    if projectID is not missing value then
                        return a reference to (to dos of container whose id of its project is projectID and status is completed and completion date is greater than or equal to lowerDate and completion date is less than upperDate)
                    end if
                    return a reference to (to dos of container whose status is completed and completion date is greater than or equal to lowerDate and completion date is less than upperDate)
                else if requestedStatus is "canceled" then
                    if projectID is not missing value then
                        return a reference to (to dos of container whose id of its project is projectID and status is canceled and cancellation date is greater than or equal to lowerDate and cancellation date is less than upperDate)
                    end if
                    return a reference to (to dos of container whose status is canceled and cancellation date is greater than or equal to lowerDate and cancellation date is less than upperDate)
                end if
            end tell
            error number 7104
        end if
    end if
    tell application id "com.culturedcode.ThingsMac"
        if projectID is not missing value then return a reference to (to dos of container whose id of its project is projectID)
        return a reference to to dos of container
    end tell
end taskReferences

on noteCandidates(container, wantedIDs)
    set candidates to {}
    repeat with wantedID in wantedIDs
        set requestedID to contents of wantedID
        tell application id "com.culturedcode.ThingsMac"
            considering case
                set matches to a reference to (to dos of container whose id is requestedID)
                if (count of matches) > 1 then error number 7112
                if (count of matches) is 1 then
                    set t to item 1 of matches
                    if id of t is not requestedID then error number 7105
                    set end of candidates to t
                end if
            end considering
        end tell
    end repeat
    return candidates
end noteCandidates

on activeTask(t)
    tell application id "com.culturedcode.ThingsMac"
        set targetID to id of t
        considering case
            set matches to to dos whose id is targetID
            if (count of matches) > 1 then error number 7112
            if (count of matches) is 0 then return missing value
            set activeReference to item 1 of matches
            if (id of activeReference) is not targetID then error number 7105
        end considering
        return activeReference
    end tell
end activeTask

on activeTaskID(targetID)
    tell application id "com.culturedcode.ThingsMac"
        considering case
            -- one projected event establishes exact unique membership without fetching references first.
            set matches to a reference to (to dos whose id is targetID)
            set matchedIDs to id of matches
            if (count of matchedIDs) > 1 then error number 7112
            if (count of matchedIDs) is 0 then return missing value
            if (item 1 of matchedIDs) is not targetID then error number 7105
            return a reference to item 1 of matches
        end considering
    end tell
end activeTaskID

on bulkEligible(candidateIDs, candidateCount)
    if (count of candidateIDs) is not candidateCount then error number 7114
    -- a mixed container needs individual reads to avoid projecting inactive children or wrappers.
    repeat with candidateID in candidateIDs
        set itemID to contents of candidateID
        set activeReference to my activeTaskID(itemID)
        if activeReference is missing value then return false
        tell application id "com.culturedcode.ThingsMac"
            if exists project id itemID then return false
            my taskCandidate(class of activeReference, false)
        end tell
    end repeat
    return true
end bulkEligible

on projectEvidence()
    tell application id "com.culturedcode.ThingsMac"
        if (count of projects) > 500 then error number 7111
        return {id of projects, name of projects, status of projects, id of area of projects, class of projects}
    end tell
end projectEvidence

on projectCountRows(container, targetID, remainingCandidates)
    tell application id "com.culturedcode.ThingsMac"
        set children to a reference to to dos of container
        -- bound the native reference set before any child properties are fetched.
        set childCount to count of children
        if childCount > remainingCandidates then error number 7111
        set childIDs to id of children
        set childStatuses to status of children
        set childProjects to id of project of children
        set childClasses to class of children
        set childDates to modification date of children
    end tell
    repeat with column in {childIDs, childStatuses, childProjects, childClasses, childDates}
        if (count of column) is not childCount then error number 7114
    end repeat
    set evidence to current application's NSMutableArray's array()
    repeat with i from 1 to childCount
        set itemID to item i of childIDs
        set activeReference to my activeTaskID(itemID)
        set isActive to activeReference is not missing value
        set isProject to false
        set observedKind to "inactive"
        if isActive then
            tell application id "com.culturedcode.ThingsMac"
                set isProject to exists project id itemID
                set ordinary to my taskCandidate(class of activeReference, isProject)
            end tell
            if ordinary then
                set observedKind to "ordinary"
                considering case
                    if (item i of childProjects) is not targetID then error number 7114
                end considering
            else
                set observedKind to "project"
            end if
        end if
        set parentID to item i of childProjects
        if parentID is missing value then set parentID to current application's NSNull's |null|()
        evidence's addObject:{itemID, (item i of childStatuses) as text, parentID, isActive, isProject, observedKind}
    end repeat
    tell application id "com.culturedcode.ThingsMac"
        -- re-read narrow columns; names, tags, deadlines and notes are unnecessary.
        considering case
            if (id of children) is not childIDs then error number 7114
            if (status of children) is not childStatuses then error number 7114
            if (id of project of children) is not childProjects then error number 7114
            if (class of children) is not childClasses then error number 7114
            if (modification date of children) is not childDates then error number 7114
        end considering
    end tell
    return evidence
end projectCountRows

on summaryRow(t)
    tell application id "com.culturedcode.ThingsMac"
        set itemID to id of t
        -- collection membership plus explicit project exclusion; wrappers alone are insufficient.
        if not my taskCandidate(class of t, exists project id itemID) then return missing value
        set itemTitle to name of t
        set itemStatus to status of t as text
        set itemTags to name of tags of t
        set deadline to my dateText(due date of t)
        set projectID to my nullableID(project of t)
        set areaID to my nullableID(area of t)
        set modifiedDate to modification date of t
        set epochDate to current date
        set day of epochDate to 1
        set year of epochDate to 1970
        set month of epochDate to 1
        set time of epochDate to 0
        if modifiedDate is missing value then
            set stamp to current application's NSNull's |null|()
        else
            set stamp to modifiedDate - epochDate
        end if
    end tell
    return {itemID, itemTitle, itemStatus, itemTags, deadline, projectID, areaID, stamp}
end summaryRow

on notesSearchSize(value)
    set s to current application's NSString's stringWithString:value
    set utf8Data to s's dataUsingEncoding:4
    set utf32Data to s's dataUsingEncoding:(current application's NSUTF32LittleEndianStringEncoding)
    return {((utf32Data's |length|()) div 4), (utf8Data's |length|()) as integer}
end notesSearchSize

on run
    try
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        set operation to (request's objectForKey:"operation") as text
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:true forKey:"ok"
        set rows to current application's NSMutableArray's array()
        set nullValue to current application's NSNull's |null|()
        with timeout of 15 seconds
            if operation is "workspace_collections" then
                set collectionKind to (request's objectForKey:"kind") as text
                set includeCounts to false
                if (request's objectForKey:"include_open_counts") is not missing value then set includeCounts to (request's objectForKey:"include_open_counts") as boolean
                if includeCounts and collectionKind is not "project" then error number 7103
                if includeCounts then
                    set initialProjects to my projectEvidence()
                    set projectTasks to current application's NSMutableArray's array()
                    set usedCandidates to 0
                end if
                tell application id "com.culturedcode.ThingsMac"
                    if collectionKind is "builtin" then
                        repeat with scopeName in {"Inbox", "Today", "Anytime", "Upcoming", "Someday", "Logbook"}
                            set targetList to my builtinList(contents of scopeName)
                            rows's addObject:{collectionKind, id of targetList, name of targetList, nullValue, nullValue, contents of scopeName}
                        end repeat
                    else
                        if collectionKind is "project" then
                            if (count of projects) > 500 then error number 7111
                            set candidates to my bounded(projects)
                        else if collectionKind is "area" then
                            if (count of areas) > 500 then error number 7111
                            set candidates to my bounded(areas)
                        else if collectionKind is "tag" then
                            if (count of tags) > 500 then error number 7111
                            set candidates to my bounded(tags)
                        else
                            error number 7104
                        end if
                        repeat with candidate in candidates
                            set t to contents of candidate
                            set parentID to nullValue
                            set itemStatus to nullValue
                            if collectionKind is "project" then
                                if class of t is not project then error number 7104
                                set parentID to my nullableID(area of t)
                                set itemStatus to status of t as text
                            else if collectionKind is "tag" then
                                if class of t is not tag then error number 7104
                                set parentID to my nullableID(parent tag of t)
                            else
                                if class of t is not area then error number 7104
                            end if
                            rows's addObject:{collectionKind, id of t, name of t, parentID, itemStatus, nullValue}
                            if includeCounts then
                                set projectID to id of t
                                set countScope to current application's NSMutableDictionary's dictionary()
                                countScope's setObject:"project" forKey:"kind"
                                countScope's setObject:projectID forKey:"id"
                                set verifiedProject to my scopedContainer(countScope)
                                set childEvidence to my projectCountRows(verifiedProject, projectID, 500 - usedCandidates)
                                set usedCandidates to usedCandidates + (childEvidence's |count|() as integer)
                                projectTasks's addObject:{projectID, childEvidence}
                            end if
                        end repeat
                    end if
                end tell
                if includeCounts then
                    considering case
                        if my projectEvidence() is not initialProjects then error number 7114
                    end considering
                    response's setObject:projectTasks forKey:"project_tasks"
                end if
            else if operation is "workspace_tasks" or operation is "workspace_notes" then
                set scope to request's objectForKey:"scope"
                set scopeContainer to my scopedContainer(scope)
                set directArea to ((scope's objectForKey:"kind") as text) is "area"
                set checkedIDs to missing value
                set individualTasks to false
                if operation is "workspace_notes" then
                    set wantedIDs to (request's objectForKey:"ids") as list
                    if (count of wantedIDs) > 100 then error number 7111
                    set candidates to my noteCandidates(scopeContainer, wantedIDs)
                    set searchByteLimit to request's objectForKey:"byte_limit"
                    set searchingNotes to searchByteLimit is not missing value
                    set usedNoteBytes to 0
                    if searchingNotes then
                        set searchByteLimit to searchByteLimit as integer
                        if searchByteLimit < 0 or searchByteLimit > 524288 then error number 7117
                    end if
                else
                    set includeActivation to false
                    if (request's objectForKey:"include_activation_date") is not missing value then set includeActivation to (request's objectForKey:"include_activation_date") as boolean
                    set history to request's objectForKey:"history"
                    set logbookProject to request's objectForKey:"logbook_project_id"
                    if logbookProject is not missing value then
                        if (scope's objectForKey:"kind") as text is not "builtin" or (scope's objectForKey:"id") as text is not "Logbook" then error number 7104
                        set logbookProject to logbookProject as text
                    end if
                    set scopeCandidates to my taskReferences(scopeContainer, history, logbookProject)
                    tell application id "com.culturedcode.ThingsMac"
                        set candidateCount to count of scopeCandidates
                        if candidateCount > 500 then error number 7111
                    end tell
                    if ((scope's objectForKey:"kind") as text) is not "builtin" then
                        if candidateCount > 1 then
                            tell application id "com.culturedcode.ThingsMac" to set candidateIDs to id of scopeCandidates
                            if my bulkEligible(candidateIDs, candidateCount) then set checkedIDs to candidateIDs
                        end if
                        if checkedIDs is missing value then
                            set individualTasks to true
                            tell application id "com.culturedcode.ThingsMac" to set candidates to my bounded(contents of scopeCandidates)
                        end if
                    end if
                end if
                if individualTasks then
                    -- container children must also be active; never expand into logged/trash children.
                    repeat with candidate in candidates
                        set t to my activeTask(contents of candidate)
                        if t is not missing value then
                            set row to my summaryRow(t)
                            if row is not missing value then
                                if not directArea or item 6 of row is nullValue then
                                    if includeActivation then
                                        tell application id "com.culturedcode.ThingsMac" to set observedActivation to «property actd» of t
                                        set end of row to my activationDateText(observedActivation)
                                        tell application id "com.culturedcode.ThingsMac" to set actualID to id of t
                                        considering case
                                            if actualID is not item 1 of row then error number 7105
                                        end considering
                                    end if
                                    rows's addObject:row
                                end if
                            end if
                        end if
                    end repeat
                else if operation is "workspace_tasks" then
                    tell application id "com.culturedcode.ThingsMac"
                        -- separate bulk property reads avoid fetching properties/notes.
                        set allIDs to id of scopeCandidates
                        if (count of allIDs) > 500 then error number 7111
                        if checkedIDs is not missing value then
                            considering case
                                if allIDs is not checkedIDs then error number 7114
                            end considering
                        end if
                        set allDates to modification date of scopeCandidates
                        set allTitles to name of scopeCandidates
                        set allStatuses to status of scopeCandidates
                        set allTags to name of tags of scopeCandidates
                        set allDeadlines to due date of scopeCandidates
                        set allProjects to id of project of scopeCandidates
                        set allAreas to id of area of scopeCandidates
                        set allClasses to class of scopeCandidates
                    end tell
                    set lifecycleFields to {}
                    if history is not missing value then set lifecycleFields to (history's objectForKey:"fields") as list
                    set allActivations to {}
                    set allCompletions to {}
                    set allCancellations to {}
                    tell application id "com.culturedcode.ThingsMac"
                        if includeActivation then set allActivations to «property actd» of scopeCandidates
                        if "completion_date" is in lifecycleFields then set allCompletions to completion date of scopeCandidates
                        if "cancellation_date" is in lifecycleFields then set allCancellations to cancellation date of scopeCandidates
                    end tell
                    set itemCount to count of allIDs
                    repeat with column in {allTitles, allStatuses, allTags, allDeadlines, allProjects, allAreas, allDates, allClasses}
                        if (count of column) is not itemCount then error number 7114
                    end repeat
                    if includeActivation and (count of allActivations) is not itemCount then error number 7114
                    if "completion_date" is in lifecycleFields and (count of allCompletions) is not itemCount then error number 7114
                    if "cancellation_date" is in lifecycleFields and (count of allCancellations) is not itemCount then error number 7114
                    set epochDate to current date
                    set day of epochDate to 1
                    set year of epochDate to 1970
                    set month of epochDate to 1
                    set time of epochDate to 0
                    repeat with i from 1 to itemCount
                        set itemID to item i of allIDs
                        set isProject to false
                        if checkedIDs is missing value then
                            tell application id "com.culturedcode.ThingsMac" to set isProject to exists project id itemID
                        end if
                        if my taskCandidate(item i of allClasses, isProject) then
                            set projectID to item i of allProjects
                            if not directArea or projectID is missing value then
                                set areaID to item i of allAreas
                                if projectID is missing value then set projectID to nullValue
                                if areaID is missing value then set areaID to nullValue
                                set stamp to item i of allDates
                                if stamp is missing value then
                                    set stamp to nullValue
                                else
                                    set stamp to stamp - epochDate
                                end if
                                set row to {itemID, item i of allTitles, (item i of allStatuses) as text, item i of allTags, my dateText(item i of allDeadlines), projectID, areaID, stamp}
                                if (count of lifecycleFields) > 0 then
                                    set observedDates to current application's NSMutableDictionary's dictionary()
                                    if "completion_date" is in lifecycleFields then observedDates's setObject:(my dateTimeText(item i of allCompletions)) forKey:"completion_date"
                                    if "cancellation_date" is in lifecycleFields then observedDates's setObject:(my dateTimeText(item i of allCancellations)) forKey:"cancellation_date"
                                    set end of row to observedDates
                                end if
                                if includeActivation then set end of row to my activationDateText(item i of allActivations)
                                rows's addObject:row
                            end if
                        end if
                    end repeat
                    tell application id "com.culturedcode.ThingsMac"
                        -- reject detectable edits across sequential bulk property events.
                        considering case
                            if (id of scopeCandidates) is not allIDs then error number 7114
                            if checkedIDs is not missing value then
                                if (id of project of scopeCandidates) is not allProjects then error number 7114
                                if (id of area of scopeCandidates) is not allAreas then error number 7114
                                if (class of scopeCandidates) is not allClasses then error number 7114
                            end if
                        end considering
                        if (modification date of scopeCandidates) is not allDates then error number 7114
                        if includeActivation then
                            if («property actd» of scopeCandidates) is not allActivations then error number 7114
                        end if
                        if "completion_date" is in lifecycleFields then
                            if (completion date of scopeCandidates) is not allCompletions then error number 7114
                        end if
                        if "cancellation_date" is in lifecycleFields then
                            if (cancellation date of scopeCandidates) is not allCancellations then error number 7114
                        end if
                    end tell
                else
                    repeat with candidate in candidates
                        set t to contents of candidate
                        tell application id "com.culturedcode.ThingsMac"
                            set itemID to id of t
                            considering case
                                set wanted to itemID is in wantedIDs
                            end considering
                            if wanted and ((scope's objectForKey:"kind") as text) is not "builtin" then
                                set t to my activeTask(t)
                                if t is missing value then error number 7114
                            end if
                            if wanted then
                                set summary to my summaryRow(t)
                                if summary is missing value then error number 7104
                                if directArea and item 6 of summary is not nullValue then error number 7104
                                considering case
                                    if item 1 of summary is not itemID then error number 7105
                                    if ((scope's objectForKey:"kind") as text) is "project" then
                                        if item 6 of summary is not ((scope's objectForKey:"id") as text) then error number 7114
                                    else if directArea then
                                        if item 7 of summary is not ((scope's objectForKey:"id") as text) then error number 7114
                                    end if
                                end considering
                                set itemNotes to notes of t
                                if searchingNotes then
                                    set noteSize to my notesSearchSize(itemNotes)
                                    if item 1 of noteSize > 20000 then error number 7113
                                    set usedNoteBytes to usedNoteBytes + item 2 of noteSize
                                    if usedNoteBytes > searchByteLimit then error number 7117
                                else
                                    if (length of itemNotes) > 20000 then error number 7113
                                end if
                                rows's addObject:{itemID, itemNotes}
                            end if
                        end tell
                    end repeat
                end if
            else
                error number 7104
            end if
        end timeout
        response's setObject:rows forKey:"rows"
        return my jsonText(response)
    on error number errorNumber
        set response to current application's NSMutableDictionary's dictionary()
        response's setObject:false forKey:"ok"
        response's setObject:errorNumber forKey:"error_number"
        return my jsonText(response)
    end try
end run
