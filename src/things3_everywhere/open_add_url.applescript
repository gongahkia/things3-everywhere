use framework "Foundation"
use scripting additions

on run
    try
        set optIn to current application's NSProcessInfo's processInfo()'s environment()'s objectForKey:"THINGS_ALLOW_WRITES"
        if optIn is missing value then error number 7101
        if (optIn as text) is not "true" then error number 7101
        set raw to current application's NSFileHandle's fileHandleWithStandardInput()'s readDataToEndOfFile()
        set request to current application's NSJSONSerialization's JSONObjectWithData:raw options:0 |error|:(missing value)
        if ((request's objectForKey:"execution") as text) is not "execute" then error number 7101
        set targetURL to (request's objectForKey:"url") as text
        considering case
            if targetURL does not start with "things:///add?" and targetURL does not start with "things:///json?" and targetURL does not start with "things:///update?" and targetURL does not start with "things:///update-project?" then error number 7200
        end considering
        open location targetURL
        return "dispatched"
    on error number codeValue
        -- no URL, notes, callbacks or exception text in output.
        return "unconfirmed"
    end try
end run
