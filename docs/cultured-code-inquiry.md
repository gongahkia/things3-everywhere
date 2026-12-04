# Cultured Code developer-support inquiry

Draft for user review; **not sent**. No authorization token is needed to review
or answer this inquiry.

Subject: Public API clarification: recurrence identity and conditional task updates

Hello Cultured Code,

I am developing a local MCP (Model Context Protocol) integration for Things on
macOS using only public AppleScript and Things URL interfaces. On Things 3.24.1,
I have not found a documented recurrence discriminator in the scripting dictionary.
Automatic updates and completion of existing tasks remain disabled; users make
manual changes in Things and the integration compares supported fields afterward.

Could you clarify the supported API contract?

1. Is there a supported read-only way to distinguish ordinary tasks, repeating
   templates and generated repeating instances?
2. Can AppleScript or the URL scheme identify series membership, including a
   generated instance's template and tasks inside repeating projects?
3. Which fields may safely be modified on generated instances? Are there
   documented guarantees about whether title, notes, tags, deadline or completion
   affect only that instance, future copies, or the template?
4. Is a conditional update supported that fails without changing anything if the
   task has changed since a previous read (for example, a revision precondition)?
5. What integration pattern do you recommend for safely editing or completing
   an existing to-do by stable ID, while excluding projects and avoiding races
   with recurrence or sync changes?

The URL documentation restricts deadline and completion updates on repeating
to-dos, but I could not find a read-only classification or conditional-update
contract. Links to supported documentation, or confirmation that these APIs are
unavailable, would be very helpful. This is a request for API semantics rather
than help debugging a custom script.

Thank you.

## References reviewed on 2026-11-16

- [AppleScript commands](https://culturedcode.com/things/support/articles/4562654/)
- [Things URL scheme](https://culturedcode.com/things/support/articles/2803573/)
- [Repeating to-dos](https://culturedcode.com/things/support/articles/2803564/)

The draft contains no user task content, task IDs, tokens or private receipts.
Sending requires separate explicit user approval.
