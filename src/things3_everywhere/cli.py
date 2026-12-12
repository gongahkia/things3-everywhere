import argparse
import json
import os
import sys

from .errors import BridgeError, unexpected_error
from .runtime import live_service
from .safety import WritePolicy
from .tools import METHODS, dispatch
from .transport import dictionary_summary, find_app
from .briefing import briefing


class PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes rejected values, which might include a misplaced secret.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid command line; use --help. Argument values are not logged.\n")


def doctor():
    result = {"writes_enabled": WritePolicy.from_env(os.environ).enabled,
              "mechanism": "AppleScript + Things URL", "cloud_sync": "unverified",
              "existing_task_execution": "blocked_recurrence_unknown"}
    try:
        app = find_app(os.environ.get("THINGS_APP_PATH"))
        result["app_found"] = True
        result["dictionary"] = dictionary_summary(app)
        result["automation_permission"] = "not_tested"
        return result, not result["dictionary"]["required_terms_present"]
    except BridgeError as error:
        result["error"] = error.public()
        return result, True


def _scalars(record, *keys):
    return {key: record[key] for key in keys if key in record and type(record[key]) in (str, int, bool)}


def summarize(result):
    # allowlist each response shape so new fields and nested receipts stay private by default.
    if "error" in result:
        return {"error": _scalars(result["error"], "code", "outcome", "retry_safe", "verification_stage",
                                  "verification_code", "creation_acknowledged", "content_verified", "destination_verified")}
    if result.get("tag_semantics") == "observed_native_tag_set":
        observed = result["observations"]
        counts = _scalars(observed, "candidate_tasks", "observed_tag_matches", "matching_tasks", "returned_items")
        if "matching_by_status" in observed:
            counts["matching_by_status"] = _scalars(observed["matching_by_status"], "open", "completed", "canceled")
        coverage = _scalars(result["coverage"], "scope_complete", "candidate_scan_complete", "global_complete",
                            "selection", "area_tasks", "logbook", "builtin_views")
        return {"observations": counts, "coverage": coverage, **_scalars(result, "notes_state", "consistency")}
    if result.get("ui_dependent"):
        return _scalars(result, "count", "selection_state", "notes_state", "consistency")
    if "tasks" in result or "collections" in result:
        return _scalars(result, "count", "limit", "page_size", "has_more", "matched_count", "scanned_count")
    if "task" in result or "collection" in result:
        return {"count": 1, "outcome": "read", **_scalars(result, "outcome")}
    if "results" in result:
        return _scalars(result, "requested_count", "found_count", "consistency")
    return _scalars(result, "outcome", "reason", "mutated", "ui_action_attempted", "retry_safe",
                    "requested_count", "attempted_count", "verified_count", "writes_enabled", "schema_version")


def main():
    parser = PrivateArgumentParser(description="Local Things bridge; call arguments are JSON on stdin.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    health = subcommands.add_parser("health", help="Read task-free runtime metadata and check dictionary compatibility.")
    health.add_argument("--compact", action="store_true", help="Omit the capability catalog.")
    subcommands.add_parser("doctor", help="Check app and scripting dictionary without reading tasks.")
    call = subcommands.add_parser("call", help="Call one tool with a JSON object on stdin (default {}).")
    call.add_argument("tool", choices=METHODS)
    call.add_argument("--summary", action="store_true", help="Print counts/outcomes without task content or IDs.")
    digest = subcommands.add_parser("digest", help="Preview Today locally or explicitly send once to Telegram.")
    digest_commands = digest.add_subparsers(dest="digest_action", required=True)
    for action in ("preview", "send-once"):
        command = digest_commands.add_parser(action)
        command.add_argument("--fake", action="store_true", help="Use synthetic demo data, without reading Things.")
        command.add_argument("--timezone", help="IANA briefing timezone; default Asia/Singapore.")
        if action == "send-once":
            command.add_argument("--execute", action="store_true", help="Actually send; otherwise dry-run only.")
    args = parser.parse_args()
    try:
        if args.command == "health":
            result = live_service(read_only=True).server_info(compact=args.compact)
            checked, failed = doctor()
            result["configured_writes_enabled"] = checked["writes_enabled"]
            result["dictionary"] = checked.get("dictionary")
            result["health_error"] = checked.get("error", {}).get("code")
        elif args.command == "doctor":
            result, failed = doctor()
        elif args.command == "digest":
            result = briefing(action=args.digest_action, fake=args.fake, zone=args.timezone,
                              execute=getattr(args, "execute", False))
            failed = result["outcome"] in ("partial", "unknown", "rejected")
        else:
            raw = "" if sys.stdin.isatty() else sys.stdin.read(100_001)
            if len(raw) > 100_000:
                raise BridgeError("INVALID_INPUT", "CLI JSON input exceeds 100000 characters.")
            try:
                arguments = json.loads(raw) if raw.strip() else {}
            except ValueError:
                raise BridgeError("INVALID_INPUT", "Provide one valid JSON object on stdin.") from None
            result, failed = dispatch(live_service(), args.tool, arguments)
            if args.summary:
                result = summarize(result)
    except BridgeError as error:
        result, failed = {"error": error.public()}, True
    except Exception:
        result, failed = {"error": unexpected_error().public()}, True
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return_code = 1 if failed else 0
    raise SystemExit(return_code)


if __name__ == "__main__":
    main()
