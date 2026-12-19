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


def summarize(result):
    if "error" in result:
        return {"error": {k: value for k, value in result["error"].items() if k != "id"}}
    if result.get('tag_semantics') == 'observed_native_tag_set':
        return {key: result[key] for key in ('observations', 'coverage', 'notes_state', 'consistency')}
    if result.get('ui_dependent'):
        return {key: result[key] for key in ('count', 'selection_state', 'notes_state', 'consistency')}
    if 'target' in result and 'ui_action_attempted' in result:
        return {key: result[key] for key in ('outcome', 'mutated', 'ui_action_attempted', 'retry_safe')}
    if "tasks" in result:
        return {key: result[key] for key in ("count", "limit", "has_more")}
    if "task" in result:
        return {"count": 1, "outcome": result.get("outcome", "read")}
    if "results" in result:
        return {key: result[key] for key in ('requested_count', 'found_count', 'consistency')}
    return {key: value for key, value in result.items() if key not in {"id", "title", "current", "fields", "proposed", "session_id", "destination", "normalized_request", "default_properties"}}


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
    from .assistant import execute_call
    from .local_approval import Approvals
    approvals = Approvals()
    with br.candidate(report["build"]):
        approvals.start_session(list(br.LIVE_CAPABILITIES), 10)
        try:
            steps = br.live_review(live_service(mcp=True), execute_call, approvals)
        finally:
            approvals.end_session()
    result["live_checks"] = steps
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
        result["next_step"] = "A live check failed. Delete the review project in Things; writes stay off for this build."
    return result, not passed


def main():
    parser = PrivateArgumentParser(description="Local Things bridge; call arguments are JSON on stdin.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("health", help="Read task-free runtime metadata and check dictionary compatibility.")
    subcommands.add_parser("doctor", help="Check app and scripting dictionary without reading tasks.")
    call = subcommands.add_parser("call", help="Call one tool with a JSON object on stdin (default {}).")
    call.add_argument("tool", choices=METHODS)
    call.add_argument("--summary", action="store_true", help="Print counts/outcomes without task content or IDs.")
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
    subcommands.add_parser("guide", help="Print instructions for command-line assistants.")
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
        print(files("things3_everywhere").joinpath("assistant_guide.md").read_text(encoding="utf-8"), end="")
        raise SystemExit(0)
    try:
        if args.command == "health":
            result = live_service(read_only=True).server_info()
            checked, failed = doctor()
            result["dictionary"] = checked.get("dictionary")
            result["health_error"] = checked.get("error", {}).get("code")
        elif args.command == "doctor":
            result, failed = doctor()
        elif args.command == "review-build":
            result, failed = review_build(args.live, args.accept)
        elif args.command == "digest":
            result, failed = briefing(fake=args.fake, zone=args.timezone), False
        elif args.command in ("plan", "apply", "session", "approval"):
            result = assistant_command(args)
            failed = result.get("outcome") == "stopped"
        else:
            arguments = read_json()
            from .assistant import WRITE_TOOLS, execute_call
            if args.tool in WRITE_TOOLS and isinstance(arguments, dict) and arguments.get("execution") == "execute":
                # command-line writes always need Touch ID: a plan, or an active session.
                result, failed = execute_call(live_service(mcp=True), args.tool, arguments)
            else:
                result, failed = dispatch(live_service(read_only=True), args.tool, arguments)
                if (args.tool in WRITE_TOOLS and isinstance(result, dict)
                        and isinstance(result.get("execution_blockers"), list)
                        and os.environ.get("THINGS_PERMISSION_PROFILE") != "read-only"
                        and os.environ.get("THINGS_ALLOW_WRITES") in (None, "true")):
                    # previews run read-only here; executing needs Touch ID (a plan or a session), not a config change.
                    result["execution_blockers"] = ["APPROVAL_REQUIRED" if code == "READ_ONLY" else code
                                                    for code in result["execution_blockers"]]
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
