import argparse
import json
import os
import sys

from .errors import BridgeError, unexpected_error
from .runtime import live_service
from .safety import WritePolicy
from .tools import CORE_NAMES, METHODS, dispatch
from .transport import dictionary_summary, find_app
from .briefing import briefing
from .validation import MAX_RESULTS
from .workspace import MAX_BYTES, SCAN_CAP


PAGE_ITEMS = {"things_query_tasks": "tasks", "things_list_collections": "collections", "things_tag_usage": "items"}


class PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes rejected values, which might include a misplaced secret.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid command line; use --help. Argument values are not logged.\n")


def doctor():
    result = {"writes_enabled": WritePolicy.from_env(os.environ).enabled,
              "mechanism": "AppleScript + Things URL", "cloud_sync": "unverified",
              "existing_task_execution": "conditional_on_opt_in_reviewed_build_and_exact_id_eligibility"}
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
        return {"observations": counts, "coverage": coverage, **_scalars(result, "notes_state", "consistency", "pages_read")}
    if result.get("ui_dependent"):
        return _scalars(result, "count", "selection_state", "notes_state", "consistency")
    if isinstance(result.get("tasks"), list) or "collections" in result or "pages_read" in result:
        return _scalars(result, "count", "limit", "page_size", "has_more", "matched_count", "scanned_count", "pages_read")
    if "task" in result or "collection" in result:
        return {"count": 1, "outcome": "read", **_scalars(result, "outcome")}
    if "results" in result:
        return _scalars(result, "requested_count", "found_count", "consistency")
    return _scalars(result, "outcome", "reason", "mutated", "ui_action_attempted", "retry_safe",
                    "requested_count", "attempted_count", "verified_count", "writes_enabled", "schema_version", "count")


def _all_pages(tool, arguments, *, counts_only):
    field = PAGE_ITEMS.get(tool)
    if field is None:
        raise BridgeError("INVALID_INPUT", "--all-pages requires a workspace query, collection list or tag item query.")
    if type(arguments) is not dict or "cursor" in arguments:
        raise BridgeError("INVALID_INPUT", "--all-pages requires a JSON object without a starting cursor.")
    if field == "items" and arguments.get("include_items") is not True:
        raise BridgeError("INVALID_INPUT", "Tag usage requires include_items=true with --all-pages.")

    # each continuation rescans the scope, so default to the largest supported page.
    request = {"page_size": MAX_RESULTS, **arguments}
    service = live_service(read_only=True)
    records, seen_ids, cursors = [], set(), set()
    cursor = totals = None
    record_bytes = 0
    try:
        while True:
            page, failed = dispatch(service, tool, {**request, "cursor": cursor} if cursor else request)
            if failed:
                return page, True
            cursor = page["next_cursor"]
            rows = page.pop(field)
            matched, scanned = page["matched_count"], page["scanned_count"]
            if totals is None:
                totals = matched, scanned
            previous = len(seen_ids)
            seen_ids.update(row["id"] for row in rows)
            if (not 0 <= matched <= scanned <= SCAN_CAP or (matched, scanned) != totals or page["truncated"]
                    or page["page_size"] != request["page_size"] or page["count"] != len(rows)
                    or len(rows) != min(request["page_size"], matched - previous)
                    or len(seen_ids) != previous + len(rows)):
                raise BridgeError("INVALID_RESPONSE", "Inconsistent pagination. No partial results returned.")
            more = len(seen_ids) < matched
            if (page["has_more"] is not more or (more and (not isinstance(cursor, str) or not cursor))
                    or (not more and cursor is not None) or cursor in cursors):
                raise BridgeError("INVALID_RESPONSE", "Invalid continuation. No partial results returned.")
            if not counts_only:
                # with default JSON separators, replacing "][" with ", " preserves the byte count.
                record_bytes += len(json.dumps(rows, ensure_ascii=True))
                if record_bytes > MAX_BYTES:
                    raise BridgeError("SNAPSHOT_LIMIT", "Combined results are too large. Narrow the scope or omit notes.")
                records.extend(rows)
            if not cursor:
                break
            cursors.add(cursor)
    finally:
        if isinstance(cursor, str) and cursor:
            service.workspace.discard_cursor(cursor)

    # only returned row counts are page-local. Scope totals already cover all matches.
    page.update(count=len(seen_ids), pages_read=len(cursors) + 1)
    if field == "items":
        page["observations"]["returned_items"] = len(seen_ids)
    if not counts_only:
        page[field] = records
    return page, False


def read_json():
    raw = "" if sys.stdin.isatty() else sys.stdin.read(100_001)
    if len(raw) > 100_000:
        raise BridgeError("INVALID_INPUT", "CLI JSON input exceeds 100000 characters.")
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError:
        raise BridgeError("INVALID_INPUT", "Provide one valid JSON object on stdin.") from None


def assistant_command(args):
    from . import assistant, local_approval
    if args.command == "approval":
        return local_approval.setup() if args.approval_action == "setup" else local_approval.status()
    if args.command == "session":
        approvals = local_approval.Approvals()
        if args.session_action == "start":
            capabilities = [c.strip() for c in args.capabilities.split(",") if c.strip()]
            with approvals.exclusive():
                return approvals.start_session(capabilities, args.minutes)
        return approvals.end_session() if args.session_action == "end" else approvals.session_status()
    if args.command == "plan":
        return assistant.plan(live_service(mcp=True), read_json())
    return assistant.apply(live_service(mcp=True), args.plan_id)


def review_build(live, accept):
    from . import build_review as br
    if accept and not live:
        raise BridgeError("INVALID_INPUT", "--accept needs --live: a build is accepted only after the live checks pass.")
    report = br.static_review(os.environ.get("THINGS_APP_PATH"))
    result = {key: report[key] for key in ("version", "build", "already_reviewed", "compared_with", "result")}
    result["differences"] = report["differences"]
    if report["result"] == "breaking_changes":
        result["next_step"] = ("Things changed something the bridge relies on. Writes stay off for this build; "
                               "the bridge needs a code update before it can be reviewed.")
        return result, True
    if not live:
        result["next_step"] = ("Already reviewed; writes are on." if report["already_reviewed"] else
                               "Looks compatible. Run with --live --accept to test writes on throwaway items and turn them on.")
        return result, False
    from . import assistant, link_token
    from .local_approval import Approvals
    approvals, token = Approvals(), link_token.saved()

    def change(steps):
        service = live_service(mcp=True)
        return assistant.apply(service, assistant.plan(service, {"steps": steps}, approvals)["plan_id"], approvals)

    def contents(id):
        body, failed = dispatch(live_service(read_only=True), "things_get", {"ids": [id]})
        return [] if failed else body["items"][0].get("contents", [])
    with br.candidate(report["build"]):
        approvals.start_session([*br.LIVE_CAPABILITIES, *(br.LINK_CAPABILITIES if token else ())], 10)
        try:
            steps = br.live_review(live_service(mcp=True), assistant.execute_call, approvals)
            if token and all(step["ok"] for step in steps):
                steps += br.link_review(change, contents)
        finally:
            approvals.end_session()
    result["live_checks"] = steps
    if not token:
        result["not_tested"] = ("Edits that need the Things token: This Evening, reminders, checklists, moves under headings and "
                                "copies. Run `things3-everywhere token set`, then this again, to include them.")
    passed = all(step["ok"] for step in steps)
    if accept and passed:
        result["reviewed_builds"] = br.accept(report, steps)
        result["next_step"] = "Accepted: writes are on for this build. Commit reviewed_builds.json."
    elif accept:
        result["next_step"] = "Not accepted: a live check failed. Writes stay off for this build."
    elif passed:
        result["next_step"] = ("Every live check passed." if report["already_reviewed"] else
                               "Every live check passed. Run again with --accept to turn writes on for this build.")
    else:
        result["next_step"] = "A live check failed. Delete any review projects left in Things; writes stay off for this build."
    return result, not passed


def main():
    parser = PrivateArgumentParser(description="Local Things bridge; call arguments are JSON on stdin.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    health = subcommands.add_parser("health", help="Read task-free runtime metadata and check dictionary compatibility.")
    health.add_argument("--compact", action="store_true", help="Omit the capability catalog.")
    subcommands.add_parser("doctor", help="Check app and scripting dictionary without reading tasks.")
    call = subcommands.add_parser("call", help="Call one tool with a JSON object on stdin (default {}).")
    call.add_argument("tool", choices=[*CORE_NAMES, *METHODS])
    call.add_argument("--summary", action="store_true", help="Print counts/outcomes without task content or IDs.")
    call.add_argument("--all-pages", action="store_true",
                      help="Collect a complete bounded query, collection list or tag item list in one read-only process.")
    subcommands.add_parser("plan", help="Preview a batch of changes from JSON on stdin; writes nothing.")
    apply = subcommands.add_parser("apply", help="Apply a plan after Touch ID (or inside an active session).")
    apply.add_argument("plan_id")
    session = subcommands.add_parser("session", help="Touch ID session that approves changes for a while.")
    session_commands = session.add_subparsers(dest="session_action", required=True)
    start = session_commands.add_parser("start")
    start.add_argument("--capabilities", required=True, help="Comma-separated, e.g. create_tasks,complete_tasks.")
    start.add_argument("--minutes", type=int, default=30)
    session_commands.add_parser("status")
    session_commands.add_parser("end")
    approval = subcommands.add_parser("approval", help="Set up or inspect Touch ID approval.")
    approval.add_argument("approval_action", choices=("setup", "status"))
    token = subcommands.add_parser("token", help="Store the Things link token, which some edits of existing items need.")
    token.add_argument("token_action", choices=("set", "status", "remove"))
    subcommands.add_parser("guide", help="Print instructions for command-line assistants.")
    watch = subcommands.add_parser("watch", help="Answer request files in one folder, for assistants that cannot run commands.")
    watch.add_argument("folder", help="An existing folder made only for the assistant.")
    watch.add_argument("-v", "--verbose", action="store_true", help="Also show the setup, timings, item IDs and error details.")
    watch.add_argument("--check", action="store_true", help="Check everything this route needs, say how to fix faults, and stop.")
    watch.add_argument("--idle", type=int, metavar="MINUTES", choices=range(0, 1441), help="Do nothing if no request is waiting; otherwise stop after this many minutes without one (0: never).")
    watch.add_argument("--log", metavar="FILE", help="Also add the detailed log to this file, without task names, for finding faults.")
    auto = subcommands.add_parser("autostart", help="Let macOS start watch when a request appears in the assistant's folder.")
    auto_commands = auto.add_subparsers(dest="autostart_action", required=True)
    auto_commands.add_parser("on").add_argument("folder", help="An existing folder made only for the assistant.")
    auto_commands.add_parser("off")
    auto_commands.add_parser("status")
    review = subcommands.add_parser("review-build", help="Check whether the installed Things build is safe for writes.")
    review.add_argument("--live", action="store_true", help="Also test every write on throwaway items (one Touch ID).")
    review.add_argument("--accept", action="store_true", help="Record the build as reviewed if every check passed.")
    digest = subcommands.add_parser("digest", help="Preview Today locally.")
    digest_commands = digest.add_subparsers(dest="digest_action", required=True)
    preview = digest_commands.add_parser("preview")
    preview.add_argument("--fake", action="store_true", help="Use synthetic demo data, without reading Things.")
    preview.add_argument("--timezone", help="IANA briefing timezone; default Asia/Singapore.")
    args = parser.parse_args()
    if args.command == "guide":
        from importlib.resources import files
        text = files("things3_everywhere").joinpath("assistant_guide.md").read_text(encoding="utf-8")
        print(text.replace("{command}", os.path.join(os.path.dirname(sys.executable), "things3-everywhere")), end="")
        raise SystemExit(0)
    try:
        if args.command == "health":
            result = live_service(read_only=True).server_info(compact=args.compact)
            checked, failed = doctor()
            result["configured_writes_enabled"] = checked["writes_enabled"]
            result["dictionary"] = checked.get("dictionary")
            result["health_error"] = checked.get("error", {}).get("code")
        elif args.command == "doctor":
            result, failed = doctor()
        elif args.command == "token":
            from . import link_token
            result, failed = {"set": link_token.save, "remove": link_token.remove,
                              "status": lambda: {"token": "saved" if link_token.saved() else "not_saved"}}[args.token_action](), False
        elif args.command == "review-build":
            result, failed = review_build(args.live, args.accept)
        elif args.command == "autostart":
            from .autostart import Autostart
            auto = Autostart()
            result = auto.on(args.folder) if args.autostart_action == "on" else getattr(auto, args.autostart_action)()
            failed = result["autostart"] == "broken"
        elif args.command == "watch":
            from .autostart import Autostart
            from .folder_bridge import watch as watch_folder
            from .watch_log import wants_color
            from .watch_check import check

            def service(read_only):
                return live_service(read_only=True) if read_only else live_service(mcp=True)

            # started by macOS, stderr is a file, and what is shown here names tasks; --log has it without them.
            unattended = args.idle is not None and args.log and not sys.stderr.isatty()

            def say(line):
                if not unattended:
                    print(line, file=sys.stderr, flush=True)
            color = wants_color(sys.stderr)
            if args.check:
                result, failed = check(args.folder, service, say=say, color=color)
            else:
                result, failed = watch_folder(args.folder, service, say=say, verbose=args.verbose, color=color, log_file=args.log,
                                              idle=args.idle, wakes=Autostart().wakes(args.folder)), False
        elif args.command == "digest":
            result, failed = briefing(fake=args.fake, zone=args.timezone), False
        elif args.command in ("plan", "apply", "session", "approval"):
            result = assistant_command(args)
            failed = result.get("outcome") == "stopped"
        else:
            arguments = read_json()
            from .assistant import WRITE_TOOLS, execute_call
            if args.all_pages:
                result, failed = _all_pages(args.tool, arguments, counts_only=args.summary)
            elif args.tool == "things_change" and isinstance(arguments, dict) and arguments.get("apply") is True:
                from . import assistant
                service = live_service(mcp=True)
                assistant._require_writable(service)
                planned = assistant.plan(service, {"steps": arguments.get("steps")})
                result = assistant.apply(service, planned["plan_id"])
                failed = result["outcome"] == "stopped"
            elif args.tool in WRITE_TOOLS and isinstance(arguments, dict) and arguments.get("execution") == "execute":
                # command-line writes always need Touch ID: a plan, or an active session.
                result, failed = execute_call(live_service(mcp=True), args.tool, arguments)
            else:
                # checking changes needs the permission-managed service, which verifies targets in full; it
                # still cannot write without an approval.
                service = live_service(mcp=True) if args.tool == "things_change" else live_service(read_only=True)
                result, failed = dispatch(service, args.tool, arguments)
                if (args.tool in WRITE_TOOLS and isinstance(result, dict)
                        and isinstance(result.get("execution_blockers"), list)
                        and os.environ.get("THINGS_PERMISSION_PROFILE") != "read-only"
                        and os.environ.get("THINGS_ALLOW_WRITES") in (None, "true")):
                    # previews run read-only here; executing needs Touch ID (a plan or a session), not a config change.
                    result["execution_blockers"] = ["APPROVAL_REQUIRED" if code == "READ_ONLY" else code
                                                    for code in result["execution_blockers"]]
            if args.summary and not failed:
                result = summarize(result)
    except BridgeError as error:
        result, failed = {"error": error.public()}, True
    except Exception:
        result, failed = {"error": unexpected_error().public()}, True
    if args.command == "call" and args.summary and failed:
        result = summarize(result)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return_code = 1 if failed else 0
    raise SystemExit(return_code)


if __name__ == "__main__":
    main()
