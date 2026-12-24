# Things3 Everywhere

A command line tool and MCP server that lets assistants read and change Things 3 on this Mac. It has to work for assistants that load MCP servers, ones that run commands, and ones that only read and write files, such as Muse.

## Design rules

- **Build general tools, not one per request.** `things_find`, `things_get` and `things_change` should cover requests nobody planned for. When a request fails, add the missing building block, not a special case. See [docs/general-tools.md](docs/general-tools.md).
- **Don't overfit to the test requests.** Check new abilities with fresh, realistic ones, ideally written by an assistant that hasn't seen the code.
- **Every change needs the owner's approval, but not one approval per item.** Batch related changes under one.
- Never report a change as done until it has been read back from Things. Never retry a write that may have gone through.
- Notifications and approval windows should look like native Mac ones. Judge them from screenshots, not from the code alone.

## Never

- Run live tests on the owner's real tasks. Create clearly made-up items, track them by exact ID, and delete only those afterwards. Follow [docs/native-acceptance.md](docs/native-acceptance.md).
- Start a live test without telling the owner first. They need to be there for Touch ID.
- Add a licence without asking.

## Checking a change

```sh
export THINGS_ALLOW_WRITES=false
.venv/bin/python scripts/test_offline.py -v
.venv/bin/python scripts/test_offline.py --checkers
.venv/bin/python scripts/check_docs.py
```

GitHub's Macs don't have Things installed, so CI skips the tests that need it. A green CI run doesn't prove those work. Run them on this Mac, and say which behaviour was only tested with a stand-in.

## Shipping

Commit and push only when asked. When asked, do all of it without checking in between steps:

1. Run the checks above.
2. Commit with a plain-language message and push `main`.
3. Wait for the "Offline verification" workflow. If it fails, fix the cause and push again.
4. Delete any test items you created in Things.
5. Say what's still missing or unproven, and suggest what to do next.
