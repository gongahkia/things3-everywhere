# Local maintenance roadmap

The supported product is the macOS stdio bridge. Things owns task state and
Things Cloud provides native synchronization. Maintenance is focused on reliable
local workflows on the reviewed Things build.

1. After a Things update, verify Automation, the scripting dictionary and read-only startup. Review the exact-ID SQLite schema before enabling existing-task writes on a new build.
2. Validate ordinary mutations, including heading ancestry, with dedicated ledger-owned fixtures. Reconcile all attempts and verify reversible cleanup.
3. Check the registered client's startup and representative tools after reconnecting. Keep persistent registration read-only.
4. Check localhost callbacks against the actual default browser when changing creation routing. Verify correlation, independent read-back, transient tabs and focus.
5. Run the [local release checks](verification.md). Record limits for unsupported operations in the [Mac setup guide](mac-setup.md).

The former distributed experiments are recoverable from repository history at
`6c962a8`. They are outside the local maintenance and release surface.
