"""Review a new Things build before the bridge trusts it for writes. See docs/build-review.md.

Writes that change existing items rely on the local Things database and scripting dictionary
looking exactly as they did when a build was reviewed. A Things update therefore switches
those writes off until the new build passes this review:

1. static: compare the database schema and the parts of the scripting dictionary the bridge
   uses against a reviewed build's fingerprint (reads nothing from your tasks);
2. live (optional, one Touch ID): exercise every write on throwaway items and check each
   result the bridge's usual way, then move the throwaway items to the Trash;
3. accept: only after both pass, record the build in reviewed_builds.json.
"""

from contextlib import closing, contextmanager
from datetime import date
import json
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import xml.etree.ElementTree as ET

from .errors import BridgeError
from .transport import find_app

REVIEWED_FILE = Path(__file__).with_name("reviewed_builds.json")
TABLES = ("TMTask", "TMChecklistItem", "TMTag", "TMTaskTag", "TMArea")
CLASSES = ("application", "list", "area", "to do", "project", "tag")
COMMANDS = ("make", "move", "schedule", "delete", "show")
LIVE_CAPABILITIES = ("create_projects", "create_tasks", "edit_tasks", "change_deadlines", "schedule_tasks",
                     "complete_tasks", "reopen_tasks", "delete_tasks", "restore_tasks", "edit_projects",
                     "complete_projects", "reopen_projects", "delete_projects", "restore_projects")
LIVE_TITLE = "Things3 Everywhere build review (safe to delete)"


def reviewed_builds(path=REVIEWED_FILE):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        builds = data["builds"]
        if type(builds) is not dict or not all(isinstance(k, str) and k.isdigit() for k in builds):
            raise ValueError()
        return builds
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def reviewed(build, path=REVIEWED_FILE):
    return isinstance(build, str) and build in reviewed_builds(path)


def installed(app_path=None):
    app = find_app(app_path)
    with (app / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    return app, str(info.get("CFBundleShortVersionString", "")), str(info.get("CFBundleVersion", ""))


def database_path():
    group = Path.home() / "Library/Group Containers/JLMPQHK86H.com.culturedcode.ThingsMac"
    from .native_observer import _answered
    files = _answered(lambda: list(group.glob("ThingsData-*/Things Database.thingsdatabase/main.sqlite")))
    if len(files) != 1:
        raise BridgeError("NATIVE_EVIDENCE_UNAVAILABLE", "Exactly one local Things database was not found.")
    return files[0]


def schema_fingerprint(db_path):
    """Column names and declared types of the tables the bridge reads. No rows are read."""
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        return {table: {row[1]: row[2] for row in db.execute(f"PRAGMA main.table_info('{table}')")}
                for table in TABLES}


def dictionary_fingerprint(app, *, run=subprocess.run):
    """The scripting-dictionary classes and commands the bridge uses, in a comparable form."""
    result = run(["/usr/bin/sdef", str(app)], capture_output=True, timeout=30, check=False)
    if result.returncode:
        raise BridgeError("DICTIONARY_UNAVAILABLE", "The Things scripting dictionary could not be read.")
    root = ET.fromstring(result.stdout)
    classes = {}
    for node in root.iter("class"):
        name = node.get("name")
        if name not in CLASSES or name in classes:
            continue
        classes[name] = {
            "code": node.get("code"), "inherits": node.get("inherits"),
            "properties": {p.get("name"): [p.get("code"), p.get("type"), p.get("access") or "rw"]
                           for p in node.findall("property")},
            "elements": sorted({e.get("type") for e in node.findall("element")}),
            "responds_to": sorted({r.get("name") for r in node.findall("responds-to")}),
        }
    commands = {}
    for node in root.iter("command"):
        name = node.get("name")
        if name in COMMANDS and name not in commands:
            commands[name] = {"code": node.get("code"),
                              "parameters": sorted(p.get("name") or "" for p in node.findall("parameter"))}
    return {"classes": classes, "commands": commands}


def _flatten(value, prefix=""):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            out.update(_flatten(item, f"{prefix}/{key}" if prefix else str(key)))
        return out
    return {prefix: value}


def compare(reference, current):
    """Paths removed or changed are breaking; added paths only need a look."""
    old, new = _flatten(reference), _flatten(current)
    return {"removed": sorted(set(old) - set(new)),
            "changed": sorted(k for k in set(old) & set(new) if old[k] != new[k]),
            "added": sorted(set(new) - set(old))}


def static_review(app_path=None, *, path=REVIEWED_FILE, db_path=None, run=subprocess.run):
    """Compare the installed build with the newest reviewed one. Reads no task content."""
    app, version, build = installed(app_path)
    builds = reviewed_builds(path)
    if not builds:
        raise BridgeError("REVIEW_UNAVAILABLE", "No reviewed build reference was found.")
    reference_build = build if build in builds else max(builds, key=int)
    reference = builds[reference_build]
    current = {"schema": schema_fingerprint(db_path or database_path()),
               "dictionary": dictionary_fingerprint(app, run=run)}
    differences = {part: compare(reference[part], current[part]) for part in ("schema", "dictionary")}
    breaking = any(d["removed"] or d["changed"] for d in differences.values())
    added = any(d["added"] for d in differences.values())
    return {"version": version, "build": build, "already_reviewed": build in builds,
            "compared_with": reference_build,
            "result": "breaking_changes" if breaking else "additions_only" if added else "identical",
            "differences": differences, "fingerprint": current}


@contextmanager
def candidate(build):
    """Let this process's checks run against the candidate build, and nothing else."""
    from . import native_observer
    original = native_observer.REVIEWED_BUILDS
    native_observer.REVIEWED_BUILDS = frozenset(original | {build})
    try:
        yield
    finally:
        native_observer.REVIEWED_BUILDS = original


def live_review(service, call, approvals):
    """Every write, once, on throwaway items; returns one entry per step. Stops at the first failure."""
    steps = []

    def step(label, tool, arguments, check=None):
        if steps and steps[-1]["ok"] is False:
            return None
        try:
            body = call(service, tool, {**arguments, "execution": "execute"}, approvals)
            body, failed = body if isinstance(body, tuple) else (body, False)
            ok = not failed and body.get("outcome") in ("verified", "completed") and (check is None or check(body))
            steps.append({"step": label, "ok": bool(ok), "outcome": body.get("outcome"),
                          "error": (body.get("error") or {}).get("code")})
            return body
        except BridgeError as error:
            steps.append({"step": label, "ok": False, "outcome": None, "error": error.code})
            return None

    project = step("create project", "things_create_project", {"fields": {"title": LIVE_TITLE}})
    project_id = (project or {}).get("id")
    task = step("create task in project", "things_create_task",
                {"fields": {"title": "Build review task"}, "destination": {"kind": "project", "id": project_id}})
    task_id = (task or {}).get("id")
    if project_id and task_id:
        step("rename task", "things_update_task", {"id": task_id, "fields": {"title": "Build review task renamed"}})
        step("set task deadline", "things_update_task", {"id": task_id, "fields": {"deadline": "2030-01-15"}})
        # Put Back supports unscheduled items only, so delete and restore before scheduling.
        step("delete task", "things_delete_task", {"id": task_id})
        step("put task back", "things_restore_task", {"id": task_id})
        step("schedule task", "things_update_task", {"id": task_id, "fields": {"when": "2030-01-04"}})
        step("complete task", "things_complete_task", {"id": task_id})
        step("reopen task", "things_update_task", {"id": task_id, "fields": {"status": "open"}})
        step("rename project", "things_update_project", {"id": project_id, "fields": {"title": LIVE_TITLE + " ✓"}})
        step("complete project and its open task", "things_update_project",
             {"id": project_id, "fields": {"status": "completed"}})
        step("reopen project", "things_update_project", {"id": project_id, "fields": {"status": "open"}})
        step("delete project", "things_delete_project", {"id": project_id})
        step("put project back", "things_restore_project", {"id": project_id})
    if project_id and all(s["ok"] for s in steps):
        step("clean up: move project to Trash", "things_delete_project", {"id": project_id})
    elif project_id:
        steps.append({"step": "cleanup skipped after a failure: delete the review project in Things",
                      "ok": False, "outcome": None, "error": None})
    return steps


def accept(report, live_steps, *, path=REVIEWED_FILE, today=None):
    """Record a build as reviewed. Refuses unless the static review found nothing breaking and every live step passed."""
    if report["result"] == "breaking_changes":
        raise BridgeError("REVIEW_FAILED", "The database or scripting dictionary changed in ways the bridge relies on.")
    if not live_steps or not all(step["ok"] for step in live_steps):
        raise BridgeError("REVIEW_FAILED", "Every live check must pass before a build is accepted.")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data["builds"][report["build"]] = {
        "version": report["version"], "reviewed_on": (today or date.today()).isoformat(),
        "method": "build_review static fingerprint and live write checks",
        "live_checks": [step["step"] for step in live_steps],
        **report["fingerprint"],
    }
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return sorted(data["builds"], key=int)
