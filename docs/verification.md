# Local verification

Run the comprehensive release check from the pinned checkout. It verifies
dependencies, the offline suite, all synthetic MCP checkers, AppleScript
compilation on macOS, and fresh stdio startup.

```sh
uv sync --frozen
review_dir="$(mktemp -d)"
THINGS_ALLOW_WRITES=false .venv/bin/python scripts/verify_release.py \
  --output "$review_dir/verification.json"
```

For registered startup, inspect the actual client's new connection with
`things_server_info`. Tool results from the active client, fresh standalone
startup, fixtures in the native app, and offline tests establish different
evidence. Check `writes_enabled` and the startup source fingerprint before
using the server.

For native write acceptance, use a dedicated instance and [ledger-owned
fixtures](native-acceptance.md). Exercise exact-ID creation and an ordinary
update, read back the results independently and verify cleanup. Observe the
default browser during callbacks as well as after completion. Keep unrelated
task content and all private run records outside the checkout.

[Operations](operations.md) · [Mac setup](mac-setup.md)
