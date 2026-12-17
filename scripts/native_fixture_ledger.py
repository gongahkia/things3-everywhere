"""Inspect or update a local acceptance ledger using supplied fixture evidence files."""

import argparse
import json
from pathlib import Path
import sqlite3

from things3_everywhere.errors import BridgeError
from things3_everywhere.fixture_ledger import FixtureLedger
from things3_everywhere.observation import ObservationSource

MAX_FILE_BYTES = 4_000_000


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON keys.")
    return value


def read_json(path):
    with path.open("rb") as stream:
        body = stream.read(MAX_FILE_BYTES + 1)
    if len(body) > MAX_FILE_BYTES:
        raise ValueError("Fixture file exceeds 4 MB.")
    return json.loads(body, object_pairs_hook=_unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a private, unique run directory.")
    init.add_argument("root", type=Path)
    init.add_argument("mode", choices=("synthetic", "disposable", "personal"))
    init.add_argument("library_id")
    init.add_argument("source_id")
    init.add_argument("epoch")
    for command in ("show", "preview", "record"):
        entry = commands.add_parser(command)
        entry.add_argument("ledger", type=Path)
        if command != "show":
            entry.add_argument("input", type=Path, help="Explicit local capture or journal event JSON file.")
    args = parser.parse_args()
    try:
        if args.command == "init":
            ledger = FixtureLedger.create(args.root, ObservationSource(args.library_id, args.source_id, args.epoch),
                                          args.mode)
            result = {**ledger.info(), "ledger": str(ledger.path)}
        else:
            ledger = FixtureLedger(args.ledger)
            if args.command == "show":
                result = ledger.records()
            else:
                body = read_json(args.input)
                if args.command == "preview":
                    result = ledger.preview(body)
                else:
                    event = body.pop("event")
                    handler = {"prepare": ledger.prepare, "receipt": ledger.receipt, "begin": ledger.begin,
                               "verify": ledger.verify, "record_absent": ledger.record_absent}[event]
                    result = handler(**body)
        print(json.dumps(result, indent=2))
    except (BridgeError, AttributeError, OSError, sqlite3.Error, ValueError, KeyError, TypeError, RecursionError):
        parser.exit(2, "Fixture ledger or evidence is invalid, conflicting or blocked. Review the local records.\n")


if __name__ == "__main__":
    main()
