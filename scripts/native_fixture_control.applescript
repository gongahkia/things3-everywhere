-- This controller is only used by native_fixture_campaign.py after ledger checks.
-- All mutation references are resolved by exact ID again in the native process.
on run argv
    set {operation, targetKind, targetID, parentID} to items 1 thru 4 of argv
    considering case
        tell application id "com.culturedcode.ThingsMac"
            if targetKind is "project" then
                set activeMatches to count of (projects whose id is targetID)
            else if targetKind is "task" then
                set activeMatches to count of (to dos whose id is targetID)
            else
                error number 7104
            end if
            set loggedMatches to count of (to dos of list "Logbook" whose id is targetID)
            set trashMatches to count of (to dos of list "Trash" whose id is targetID)
            if operation is "inspect" then return {activeMatches, loggedMatches, trashMatches}
            if trashMatches is not 0 or activeMatches > 1 or loggedMatches > 1 then error number 7106
            if targetKind is "project" then
                if operation is not in {"trash", "check_trash"} or activeMatches is not 1 or loggedMatches is not 0 then error number 7106
                set targetItem to a reference to project id targetID
                if class of targetItem is not project or id of targetItem is not targetID then error number 7105
                if status of targetItem is not open or area of targetItem is not missing value then error number 7106
                if (count of to dos of targetItem) is not 0 then error number 7106
                if (count of (to dos of list "Logbook" whose id of its project is targetID)) is not 0 then error number 7106
            else
                if activeMatches + loggedMatches is 0 then error number 7106
                if exists project id targetID then error number 7104
                if activeMatches is 0 then
                    set targetItem to a reference to to do id targetID of list "Logbook"
                else
                    set targetItem to a reference to to do id targetID
                end if
                if class of targetItem is not in {«class tstk», «class tslt»} or id of targetItem is not targetID then error number 7105
                set targetProject to project of targetItem
                if targetProject is missing value then error number 7106
                if class of targetProject is not project or id of targetProject is not parentID then error number 7105
            end if
            if operation is "check_trash" then
                return "eligible"
            else if operation is "trash" then
                delete targetItem
            else if operation is "complete" and status of targetItem is open then
                set status of targetItem to completed
            else if operation is "cancel" and status of targetItem is open then
                set status of targetItem to canceled
            else if operation is "reopen" and status of targetItem is not open then
                set status of targetItem to open
            else if operation is "rename" and status of targetItem is open then
                set name of targetItem to item 5 of argv
            else if operation is "notes" and status of targetItem is open then
                set notes of targetItem to item 5 of argv
            else if operation is "clear_deadline" and status of targetItem is open then
                delete due date of targetItem
            else if operation is "set_deadline" and status of targetItem is open then
                set due date of targetItem to my calendarDate(argv)
            else if operation is "move_project" and status of targetItem is open then
                set destinationID to item 5 of argv
                if destinationID is parentID then error number 7106
                set matchingProjects to projects whose id is destinationID
                if (count of matchingProjects) is not 1 then error number 7106
                set destinationProject to item 1 of matchingProjects
                if class of destinationProject is not project or id of destinationProject is not destinationID or status of destinationProject is not open then error number 7105
                set project of targetItem to destinationProject
            else if operation is "schedule" and status of targetItem is open then
                schedule targetItem for my calendarDate(argv)
            else
                error number 7103
            end if
        end tell
    end considering
    return "dispatched"
end run

on calendarDate(argv)
    set requestedDate to current date
    set day of requestedDate to 1
    set year of requestedDate to (item 5 of argv) as integer
    set month of requestedDate to (item 6 of argv) as integer
    set day of requestedDate to (item 7 of argv) as integer
    set time of requestedDate to 0
    return requestedDate
end calendarDate
