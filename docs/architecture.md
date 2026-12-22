# Local architecture

Things3Everywhere runs on macOS as a stdio MCP server for Codex and T3 Code.
The CLI and MCP share the same tool validation and service. Things 3 owns task
storage and Things Cloud handles any cross-device synchronization.

- The [launcher](../scripts/run_mcp.sh) selects the checkout's pinned Python environment. Each host session starts its own process with writes disabled by default.
- The [service](../src/things3_everywhere/service.py) serializes writes within the process and checks exact-ID read-back. Public AppleScript handles reads, Inbox creation, ordinary task updates, and the accepted native container actions.
- Project and direct-area task creation and project creation use documented Things URLs. A one-shot receiver correlates acknowledgments. The default receiver binds to a temporary port on `127.0.0.1`. An optional macOS background app delivers callbacks via a private Unix socket. A success callback supplies an ID for independent native read-back. [Callback setup](mac-setup.md#browser-behavior)
- For existing-task eligibility, the build-scoped [observer](../src/things3_everywhere/native_observer.py) opens a bounded, read-only SQLite WAL snapshot. It checks exact IDs, the reviewed schema, recurrence markers, and project and heading ancestry. The native write remains an Apple Event. Checks are sequential relative to Things and Things Cloud.
- Command-line assistants plan changes and apply them after a Touch ID approval signed by a Secure Enclave key, or within a signed, time-limited session. [Command-line assistants](command-line-assistants.md)
- The [folder bridge](../src/things3_everywhere/folder_bridge.py) answers request files in one folder while `watch` runs, for assistants that can only use files. It reuses the same plans and approval, and treats the folder as untrusted. [Shared-folder assistants](shared-folder-assistants.md)
- The [fixture ledger](../src/things3_everywhere/fixture_ledger.py) records acceptance intent, exact ownership and cleanup verification in a separate private local file. [Native acceptance](native-acceptance.md)

The bridge has no remote endpoint, replica, sync agent, enrollment, or external
delivery integration. Only Things itself needs to be installed for native use.

[Mac setup](mac-setup.md) · [Operations](operations.md) · [Maintenance roadmap](observation-tranches.md)
