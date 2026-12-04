#!/bin/sh
set -eu
bridge_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
if [ ! -x "$bridge_root/.venv/bin/python" ]; then
    printf '%s\n' '{"error":{"code":"EXECUTABLE_MISSING","recovery":"Run python3 scripts/setup.py --apply from the checkout, then reconnect Codex."}}' >&2
    exit 1
fi
export THINGS_BRIDGE_CHECKOUT="$bridge_root"
exec "$bridge_root/.venv/bin/python" "$bridge_root/src/things3_everywhere/bootstrap.py"
