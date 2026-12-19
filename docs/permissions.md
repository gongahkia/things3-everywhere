# Local MCP permissions

| Profile | What a connection can do |
| --- | --- |
| Read-only | Read and preview. An explicit startup restriction cannot be lifted using MCP. |
| Interactive | Read and preview. A trusted MCP form approves each exact execution or a requested session scope. This is the default for new registrations. |
| Trusted session | Execute only the approved capabilities until expiry or the end of this stdio connection. A user may configure the scope locally for clients without a working approval UI. |

Use `things_server_info` for permission status, expiry, advertised form support,
callback status and stale-process diagnostics. It is a read-only tool.
`things_permissions` is the control tool.

- “Enable ordinary task edits for this session” requests `edit_tasks`.
- “Allow creating tasks but not completing them” requests `create_tasks` only.
  Use `restrict` to narrow an active grant immediately.
- “Allow scheduling and deadline changes for 30 minutes” requests
  `schedule_tasks` and `change_deadlines` with `minutes: 30`.
- “Return to read-only mode” uses `action: read_only`. An Interactive startup
  can later resume per-operation confirmation with `action: interactive`.
- “Tell me what Things permissions you have” uses `things_server_info`.

Approved scopes replace the prior scope. Omit `minutes` for the connection
lifetime, or specify 1–480 minutes. A form shows the exact tool request or
capabilities and duration. Decline, cancellation, a failed form, and chat or
tool arguments claiming approval grant no authority. A user-confirmed form
response from the connected host is the trust boundary. Use a client whose
elicitation UI you trust. Codex's noninteractive exec mode can advertise forms
while canceling interactive requests. The ordinary client approval for calling
an MCP tool is separate from the server's form approval.

## One-time registration migration

For new Codex registrations from the checkout, run:

```sh
uv sync --frozen
codex mcp add things3-everywhere -- "$PWD/scripts/run_mcp.sh"
```

For an existing read-only registration, deliberately remove the
`THINGS_ALLOW_WRITES=false` entry in the server's environment in Codex
configuration (or the equivalent T3 Code or other local client setting).
Keep its absolute launcher path and reconnect the client once. Call
`things_server_info` and verify `permissions.profile` is `interactive`.
Keep the explicit false setting if the client should stay locked read-only.

For a client without trusted forms, configure both of these values once in its
MCP server environment and reconnect:

```toml
[mcp_servers.things3-everywhere.env]
THINGS_PERMISSION_PROFILE = "trusted-session"
THINGS_WRITE_CAPABILITIES = "edit_tasks,create_tasks,change_deadlines,schedule_tasks"
```

This grant is deliberate and starts on each new server connection. In that
configuration, the startup scope is a ceiling and the compatibility route
requires no form for included operations. A revoked grant still requires a
trusted confirmation or a deliberate fresh startup to restore. Use
`THINGS_PERMISSION_PROFILE=read-only` to lock other connections. Explicit legacy
`THINGS_ALLOW_WRITES=false` takes precedence. Legacy explicit true alone
continues to opt into the full previous write scope, which excludes
`delete_tasks`, `delete_projects`, `restore_tasks` and `restore_projects`; name
those explicitly. Prefer an enumerated scope.

## Boundaries

The final native dispatch claims the permission under the same lock used for
revocation. A reduction invalidates pending forms and unclaimed native
operations, including remaining items in a batch. A dispatch already claimed
can finish and its verification or uncertainty is preserved. Expiry does not
undo a mutation. Existing recurrence, ancestry, build and exact-ID checks apply
independently of permissions.

Connection grants are held in memory and never exported as tokens. Restart
drops dynamic grants. Conversations sharing one stdio connection share its
grant. This permission system is not a security sandbox against a local agent
with unrestricted shell or filesystem access. User-owned startup configuration
and the MCP client's form implementation are trusted.

Assistants that run commands instead of MCP use the command line, where every
write needs Touch ID for a batch or a session: [command-line assistants](command-line-assistants.md).

[Local setup](mac-setup.md) · [Operations](operations.md)
