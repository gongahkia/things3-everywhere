"""Run isolated, ledger-owned native controls through dedicated stdio and AppleScript."""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic
from uuid import uuid4

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.fixture_ledger import CALLBACK_METHOD, CAMPAIGN_SOURCE, READBACK_METHOD, REMOVE, FixtureLedger
from things3_everywhere.native_observer import NativeObserver
from things3_everywhere.observation import ObservationSource
from things3_everywhere.project_creation import ProjectContainerURLTransport
from things3_everywhere.safety import WritePolicy
from things3_everywhere.server import serve
from things3_everywhere.service import ThingsService
from things3_everywhere.url_creation import ProjectURLTransport

SCRIPT = Path(__file__).with_name("native_fixture_control.applescript")


def require(condition, step):
    if not condition:
        raise ValueError(f"Native fixture verification failed at {step}.")


class FixtureRun:
    def __init__(self, ledger):
        self.ledger = ledger
        self.info = ledger.info()
        if self.info["mode"] != "personal" or self.info["source"]["source_id"] != CAMPAIGN_SOURCE:
            raise ValueError("Expected a dedicated local-campaign ledger.")
        run = self.info["run_id"]
        self.fields = {
            "P": {"title": f"{run} Identity and Lifecycle"},
            "D": {"title": f"{run} Movement destination"},
            "A": {"title": f'{run} Duplicate "雪"', "notes": "first\n雪", "deadline": "2030-02-03"},
            "B": {"title": f'{run} Duplicate "雪"'},
        }

    def label(self, kind, fields):
        allowed = ("P", "D") if kind == "project" else ("A", "B")
        label = next((key for key in allowed if fields == self.fields[key]), None)
        if not label:
            raise BridgeError("FIXTURE_SCOPE", "Creation differs from the authorized fixture fields.")
        return label

    def reserve(self, kind, fields, parent_id):
        label = self.label(kind, fields)
        parent = None if kind == "project" else self.ledger.owned("P")[0]
        if (parent_id != (parent["native_id"] if parent else None)
                or (parent is not None and parent["kind"] != "project")):
            raise BridgeError("FIXTURE_SCOPE", "Creation is outside the exact authorized fixture request.")
        # A prepared intent, including a crash gap, prevents a second native dispatch.
        self.ledger.prepare(label, kind, parent=parent)
        return label

    def acknowledge(self, kind, fields, ref):
        # retain the recovery ID across crashes without granting cleanup authority.
        self.ledger.receipt(self.label(kind, fields), "ambiguous", {
            "method": CALLBACK_METHOD,
            "time": datetime.now(timezone.utc).isoformat(),
        }, ref={"kind": kind, "native_id": ref})

    def authorize_existing_dispatch(self, payload):
        ref, parent = self.ledger.owned("A")
        if (ref != {"kind": "task", "native_id": payload["id"]}
                or payload["parent_context"] != {"project_id": parent["native_id"], "area_id": None}):
            raise BridgeError("FIXTURE_SCOPE", "Existing-task writes are limited to the exact owned fixture.")
        key, value = next(iter(payload["fields"].items()))
        if key == "project_id" and self.ledger.owned("D")[0] != {"kind": "project", "native_id": value}:
            raise BridgeError("FIXTURE_SCOPE", "Movement requires the exact owned destination project.")
        action = f"{key}-{value}" if key in {"status", "deadline"} else key
        if key == "status" and value == "open":
            action += "-" + payload["status"]
        path = self.ledger.path.parent / f"A-exec-{action}.json"
        with path.open("x") as stream:
            json.dump(payload, stream)
            stream.flush()
            os.fsync(stream.fileno())

    def confirm(self, kind, fields, result):
        label = self.label(kind, fields)
        fixture = next(f for f in self.ledger.records()["fixtures"] if f["label"] == label)
        ref = {"kind": kind, "native_id": result["id"]}
        receipts = fixture["receipts"]
        verified = ("creation_acknowledged", "content_verified", "destination_verified")
        if (fixture["state"] != "pending" or len(receipts) != 1 or receipts[0]["outcome"] != "ambiguous"
                or receipts[0]["evidence"].get("method") != CALLBACK_METHOD
                or receipts[0]["ref"] != ref or result["outcome"] != "verified" or result[kind]["id"] != result["id"]
                or not all(result.get(key) is True for key in verified)):
            raise ValueError("Fixture callback and creation readback disagree.")
        self.ledger.receipt(label, "confirmed", {
            "method": READBACK_METHOD, "time": datetime.now(timezone.utc).isoformat(),
        }, ref=ref)
        self.ledger.owned(label)

    def native(self, label, operation, *args, capture=None, review=None):
        ref, parent = self.ledger.owned(label)
        if review is not None and (operation != "trash" or review["ref"] != ref):
            raise ValueError("Reviewed cleanup does not authorize this operation or target.")
        if operation != "inspect":
            _, row = self.observed(label)
            if (row is None or row["type"] != {"task": 0, "project": 1}[ref["kind"]]
                    or row["trashed"] != 0 or row["leavesTombstone"] != 0):
                raise ValueError("Fixture is missing or inactive at the native boundary.")
            if row["has_rule"] or row["has_repeater"] or row["rt1_repeatingTemplate"] is not None:
                raise ValueError("Recurrence evidence contradicts the ordinary fixture receipt.")
            if operation == "trash":
                if ref["kind"] == "project":
                    with NativeObserver.local().snapshot() as db:
                        if db.project_children(ref["native_id"]):
                            raise ValueError("Project contains active or logged children.")
                        known = {self.ledger.owned(f["label"])[0]["native_id"]
                                 for f in self.ledger.records()["fixtures"] if f["parent"] == ref}
                        if db.project_children(ref["native_id"], include_trashed=True) - known:
                            raise ValueError("Project contains unowned trashed children.")
            elif ref["kind"] != "task" or operation not in {
                "complete", "cancel", "reopen", "rename", "notes", "clear_deadline", "schedule",
                "set_deadline",
                "move_project",
            }:
                raise ValueError("Unsupported fixture operation.")
            if ref["kind"] == "task":
                if (row["project"] != parent["native_id"] or row["heading"] is not None
                        or row["checklistItemsCount"] not in (0, None)):
                    raise ValueError("Task placement or structure differs from the authorized fixture.")
                if operation == "trash":
                    with NativeObserver.local().snapshot() as db:
                        if db.checklist(ref["native_id"]):
                            raise ValueError("Task contains checklist entries.")
                if operation == "move_project":
                    destination, destination_parent = self.ledger.owned("D")
                    if destination["kind"] != "project" or destination_parent is not None or args != (destination["native_id"],):
                        raise ValueError("Movement requires the exact owned fixture destination.")
                    with NativeObserver.local().snapshot() as db:
                        for owner in (parent, destination):
                            project_row = db.task(owner["native_id"])
                            if (project_row is None or project_row["type"] != 1 or project_row["status"] != 0
                                    or project_row["trashed"] != 0 or project_row["leavesTombstone"] != 0
                                    or project_row["has_rule"] or project_row["has_repeater"]
                                    or project_row["rt1_repeatingTemplate"] is not None):
                                raise ValueError("A fixture project is unavailable or has contradictory recurrence evidence.")
            if operation == "trash":
                if self._script("check_trash", ref, parent) != '"eligible"':
                    raise ValueError("The exact native target is not eligible for Trash.")
                if capture is None:
                    raise ValueError("Cleanup requires a fresh capture.")
                attempt = (self.ledger.begin(label, REMOVE, capture) if review is None
                           else self.ledger.begin_reviewed_removal(label, capture=capture, **review))
                if not attempt["new"]:
                    raise ValueError("Cleanup dispatch is already journaled.")
            else:
                attempt_file = self.ledger.path.parent / f"{label}-{operation}.json"
                with attempt_file.open("x") as stream:
                    json.dump({"ref": ref, "operation": operation, "arguments": args}, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
        try:
            return self._script(operation, ref, parent, *args)
        except RuntimeError as error:
            if operation != "inspect":
                suffix = "-reviewed" if review is not None else ""
                with (self.ledger.path.parent / f"{label}-{operation}{suffix}-failure.txt").open("x") as stream:
                    stream.write(str(error) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
            raise

    def _script(self, operation, ref, parent, *args):
        result = subprocess.run(
            ["/usr/bin/osascript", "-s", "s", str(SCRIPT), operation, ref["kind"], ref["native_id"],
             parent["native_id"] if parent else "", *args], capture_output=True, text=True, timeout=15,
            env={**os.environ, "THINGS_ALLOW_WRITES": "false"},
        )
        if result.returncode:
            numbers = re.findall(r"\((-?\d+)\)", result.stderr)
            raise RuntimeError(f"Fixture native {operation} failed ({', '.join(numbers) or 'no error number'}).")
        return result.stdout.strip()

    def observed(self, label):
        ref, _ = self.ledger.owned(label)
        with NativeObserver.local().snapshot() as db:
            return ref, db.task(ref["native_id"])

    def capture(self, *, moved_parent=None):
        items = []
        owned = self.ledger.records(owned_only=True)["fixtures"]
        for fixture in owned:
            label = fixture["label"]
            ref, row = self.observed(label)
            if row is None:
                continue
            active, logged, trashed = json.loads(self.native(label, "inspect").replace("{", "[").replace("}", "]"))
            if (row["trashed"] == 1 and (active or logged)) or (trashed and row["trashed"] != 1):
                raise ValueError("Native and database fixture scopes disagree.")
            if active > 1 or logged > 1 or trashed > 1:
                raise ValueError("Duplicate fixture membership.")
            scopes = {"active": "present" if active and not logged else "absent",
                      "logbook": "present" if logged else "absent"}
            if not active and not logged and row["trashed"] != 1:
                scopes = dict.fromkeys(scopes, "unavailable")
            native_parent = row["project"] if ref["kind"] == "task" else row["area"]
            parent = fixture["parent"]
            if label == "A" and moved_parent is not None:
                parent = moved_parent
            expected_parent = parent["native_id"] if parent else None
            children = None
            if ref["kind"] == "task" and row["checklistItemsCount"] in (None, 0):
                children = []
            elif ref["kind"] == "project" and row["trashed"] == 0:
                with NativeObserver.local().snapshot() as db:
                    child_ids = db.project_children(ref["native_id"])
                verified_children = [f["ref"] for f in owned if f["ref"]["native_id"] in child_ids]
                if len(verified_children) == len(child_ids):
                    children = verified_children
            items.append({"ref": ref, "parent": parent, "identity_verified": native_parent == expected_parent,
                          "scopes": scopes, "role": "ordinary", "template": None, "generation": None,
                          "children": children, "generated": None, "trash_native_count": trashed,
                          "trash_observed": row["trashed"] == 1})
        return {"run_id": self.info["run_id"], "source": self.info["source"],
                "capture_id": uuid4().hex, "items": items}

    def cleanup(self):
        for label in ("A", "B", "P", "D"):
            try:
                capture = self.capture()
                planned = next((row for row in self.ledger.preview(capture) if row["label"] == label), None)
                if planned is None:
                    continue
                fixture = next(f for f in self.ledger.records()["fixtures"] if f["label"] == label)
                if planned["state"] == "candidate":
                    try:
                        self.native(label, "trash", capture=capture)
                    finally:
                        capture = self.capture()
                        current = next(f for f in self.ledger.records()["fixtures"] if f["label"] == label)
                        if current["cleanup"]:
                            self.ledger.verify(current["cleanup"][-1]["attempt"], capture)
                    attempt = current["cleanup"][-1]
                elif fixture["cleanup"] and fixture["cleanup"][-1]["verified"] is None:
                    attempt = fixture["cleanup"][-1]
                else:
                    print("cleanup", label, planned["state"], planned.get("reason", ""))
                    continue
                state = self.ledger.verify(attempt["attempt"], capture)
                item = next((entry for entry in capture["items"] if entry["ref"] == fixture["ref"]), {})
                print("cleanup", label, state, "trash:", item.get("trash_observed"))
            except (ValueError, RuntimeError, BridgeError, OSError, subprocess.SubprocessError) as error:
                print("cleanup", label, "unresolved", type(error).__name__)
        return self.ledger.preview(self.capture())


class FixtureAdapter(ThingsAppleScriptAdapter):
    def __init__(self, run, policy):
        self.fixture_run = run
        super().__init__(policy)
        self.transport.existing_scope = run.authorize_existing_dispatch
        self.url_transport = ProjectURLTransport(policy, validate_destination=self.prepare_creation)
        self.project_transport = ProjectContainerURLTransport(policy, validate_destination=self.prepare_project)
        # Guard the final dispatch paths, including internally reused transport calls.
        task_send = self.url_transport._send
        project_send = self.project_transport._send

        def send_task(prepared, execution, *, deadline):
            if prepared.destination_kind != "project":
                raise BridgeError("FIXTURE_SCOPE", "Only the owned project can receive test tasks.")
            run.reserve("task", prepared.fields, prepared.destination_id)
            return task_send(prepared, execution, deadline=deadline)

        def send_project(prepared, execution, *, deadline):
            run.reserve("project", prepared.fields, prepared.area_id)
            return project_send(prepared, execution, deadline=deadline)

        self.url_transport._send = send_task
        self.project_transport._send = send_project

    def create_task(self, fields, *, execution="preview", destination=None):
        if not destination or destination.get("kind") != "project" or destination.get("id") != self.fixture_run.ledger.owned("P")[0]["native_id"]:
            raise BridgeError("FIXTURE_SCOPE", "Only the owned project can receive test tasks.")
        ref = super().create_task(fields, execution=execution, destination=destination)
        self.fixture_run.acknowledge("task", fields, ref)
        return ref

    def create_project(self, fields, *, area_id=None, execution="preview"):
        ref = super().create_project(fields, area_id=area_id, execution=execution)
        self.fixture_run.acknowledge("project", fields, ref)
        return ref

    def create_area(self, *args, **kwargs):
        raise BridgeError("FIXTURE_SCOPE", "Area creation is excluded from the fixture campaign.")

    def create_tag(self, *args, **kwargs):
        raise BridgeError("FIXTURE_SCOPE", "Tag creation is excluded from the fixture campaign.")


class FixtureService(ThingsService):
    """Exercise the ordinary update contract against the one owned deadline control."""

    def _create_and_verify(self, fields, destination, backend):
        result = super()._create_and_verify(fields, destination, backend)
        self.adapter.fixture_run.confirm("task", fields, result)
        return result

    def create_project(self, fields, execution="preview", area_id=None):
        result = super().create_project(fields, execution, area_id)
        if execution == "execute":
            self.adapter.fixture_run.confirm("project", fields, result)
        return result

    def update_task(self, id, fields, execution="preview"):
        if execution == "preview":
            return super().update_task(id, fields, execution=execution)
        self.policy.require(execution)
        run = self.adapter.fixture_run
        if fields != {"deadline": "2030-02-04"} or run.ledger.owned("A")[0] != {"kind": "task", "native_id": id}:
            raise BridgeError("FIXTURE_SCOPE", "Only the authorized fixture deadline can be changed.")
        with self._writes:
            expected = {**self._get(id).public(), **fields}

            def dispatch():
                run.native("A", "set_deadline", *fields["deadline"].split("-"))
                return id

            return self._write_and_verify(dispatch, expected, id)


async def exercise(run, deadline_probe=False, move_probe=False, ordinary_probe=False):
    args = [__file__, "--server", str(run.ledger.path)]
    if ordinary_probe:
        args.append("--ordinary-probe")
    params = StdioServerParameters(command=sys.executable, args=args, env={"THINGS_TOOLSET": "detailed"})
    with anyio.fail_after(180), open(os.devnull, "w") as stderr:
        async with stdio_client(params, errlog=stderr) as streams, ClientSession(*streams) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()
            print("stdio", initialized.serverInfo.name, len(tools.tools))

            async def call(name, arguments, *, error=None):
                start = monotonic()
                receipt = await session.call_tool(name, arguments)
                body = receipt.structuredContent
                print(name, round(1000 * (monotonic() - start)), "ms",
                      (body or {}).get("error", {}).get("code", (body or {}).get("outcome", "ok")))
                if receipt.isError != bool(error) or error and body["error"]["code"] != error:
                    raise ValueError(f"Unexpected MCP result from {name}.")
                return body

            await call("things_server_info", {})
            await call("things_create_project", {"fields": run.fields["P"], "execution": "execute"})
            project = run.ledger.owned("P")[0]["native_id"]
            destination = {"kind": "project", "id": project}
            if deadline_probe or move_probe or ordinary_probe:
                await call("things_create_task", {"fields": run.fields["A"], "destination": destination, "execution": "execute"})
                if ordinary_probe and move_probe:
                    await check_ordinary_move(run, call, project)
                    return
                if ordinary_probe:
                    await check_ordinary(run, call, project)
                if deadline_probe:
                    await check_deadline(run, call, project)
                if move_probe:
                    await check_move(run, call, project)
                return
            await call("things_create_project", {"fields": run.fields["P"], "execution": "execute"},
                       error="PROJECT_NAME_EXISTS")
            for label in ("A", "B"):
                await call("things_create_task", {"fields": run.fields[label], "destination": destination, "execution": "execute"})
            first, second = (run.ledger.owned(label)[0]["native_id"] for label in ("A", "B"))
            require(first != second, "distinct task IDs")
            await call("things_get_collection", {"kind": "project", "id": project})
            page = await call("things_query_tasks", {"scope": destination, "page_size": 1})
            next_page = await call("things_query_tasks", {"scope": destination, "page_size": 1, "cursor": page["next_cursor"]})
            require({page["tasks"][0]["id"], next_page["tasks"][0]["id"]} == {first, second}, "project pagination")
            await call("things_get_task", {"id": f"{run.info['run_id']}-miss", "include_notes": False}, error="NOT_FOUND")
            await call("things_create_task", {"fields": run.fields["A"], "destination": destination, "execution": "preview"})

            async def read(statuses):
                args = {"ids": [first, second], "include_notes": True, "include_parent": True, "include_activation_date": True}
                batch = await call("things_get_tasks", args)
                require(batch["found_count"] == 2, "batch identity")
                require(all(result["parent_context"]["project_id"] == project for result in batch["results"]),
                        "batch placement")
                tasks = [result["task"] for result in batch["results"]]
                require([task["status"] for task in tasks] == statuses, "batch statuses")
                return tasks

            baseline = await read(["open", "open"])
            require(baseline[0]["title"] == baseline[1]["title"] and baseline[0]["notes"] == run.fields["A"]["notes"],
                    "duplicate titles and notes")
            require(baseline[0]["deadline"] == "2030-02-03", "initial deadline")
            for label in ("P", "A", "B"):
                _, row = run.observed(label)
                require(row is not None, "observer identity")
                print("exact observer", label, {key: row[key] for key in
                      ("type", "status", "trashed", "leavesTombstone", "has_rule", "has_repeater", "start", "startDate", "reminderTime")})
            run.native("A", "rename", run.fields["A"]["title"] + " edited")
            renamed = await read(["open", "open"])
            require(renamed == [{**baseline[0], "title": run.fields["A"]["title"] + " edited"}, baseline[1]],
                    "rename")
            run.native("A", "notes", "edited\n雪")
            edited_notes = await read(["open", "open"])
            require(edited_notes == [{**renamed[0], "notes": "edited\n雪"}, renamed[1]], "notes edit")
            try:
                run.native("A", "clear_deadline")
            except RuntimeError as error:
                print(str(error))
                require(await read(["open", "open"]) == edited_notes, "failed deadline clear")
                deadline = edited_notes[0]["deadline"]
            else:
                deadline = None
                require(await read(["open", "open"]) == [{**edited_notes[0], "deadline": deadline}, edited_notes[1]],
                        "deadline clear")
            when = date.today() + timedelta(days=3)
            run.native("A", "schedule", str(when.year), str(when.month), str(when.day))
            edited = await read(["open", "open"])
            require(edited[0]["title"].endswith(" edited") and edited[0]["notes"] == "edited\n雪" and edited[0]["deadline"] == deadline,
                    "schedule preservation")
            require(edited[1] == baseline[1], "unchanged control")
            require(edited[0]["activation_date"].startswith(when.isoformat()), "activation date")
            print("schedule observed", when, "store value", run.observed("A")[1]["startDate"])
            run.native("A", "complete")
            await read(["completed", "open"])
            # Scope only this run's two IDs, even when Things logs asynchronously.
            run.native("B", "cancel")
            await read(["completed", "canceled"])
            membership = await call("things_get_tasks", {"ids": [first, second], "include_membership": True})
            print("MCP membership after lifecycle", [entry["membership"] for entry in membership["results"]])
            print("fixture active/logbook", [(item["scopes"], item["trash_observed"]) for item in run.capture()["items"]])
            run.native("A", "reopen")
            await read(["open", "canceled"])
            run.native("B", "reopen")
            await read(["open", "open"])


async def check_deadline(run, call, project):
    target = run.ledger.owned("A")[0]["native_id"]
    args = {"id": target, "include_notes": True, "include_parent": True, "include_activation_date": True}
    before = await call("things_get_task", args)
    require(before["parent_context"]["project_id"] == project, "deadline parent")
    require(before["task"]["id"] == target and before["task"]["deadline"] == "2030-02-03", "deadline baseline")
    receipt = await call("things_update_task", {"id": target, "fields": {"deadline": "2030-02-04"}, "execution": "execute"})
    require(receipt["outcome"] == "verified" and receipt["id"] == target, "deadline update receipt")
    updated = await call("things_get_task", args)
    require(updated == {**before, "task": {**before["task"], "deadline": "2030-02-04"}}, "deadline update")
    run.native("A", "clear_deadline")
    after = await call("things_get_task", args)
    require(after == {**before, "task": {**before["task"], "deadline": None}}, "deadline removal")
    print("deadline cleared with verified exact ID, parent, activation, notes, title, tags and status")


async def check_ordinary(run, call, project):
    target = run.ledger.owned("A")[0]["native_id"]
    args = {"id": target, "include_parent": True, "include_activation_date": True}
    expected = await call("things_get_task", args)
    assert expected["parent_context"] == {"project_id": project, "area_id": None}
    when = (date.today() + timedelta(days=3)).isoformat()
    planned = [
        ("title", run.fields["A"]["title"] + " edited"),
        ("notes", "Updated notes\n雪"),
        ("deadline", "2030-02-04"),
        ("deadline", None),
        ("when", when),
        ("status", "completed"),
        ("status", "open"),
        ("status", "canceled"),
        ("status", "open"),
    ]
    for key, value in planned:
        request = {"id": target, "fields": {key: value}, "execution": "execute"}
        if (key, value) == ("status", "completed"):
            response = await call("things_complete_task", {"id": target, "execution": "execute"})
        else:
            response = await call("things_update_task", request)
        assert response["outcome"] == "verified" and response["id"] == target
        observed = await call("things_get_task", args)
        if key == "when":
            assert observed["task"]["activation_date"][:10] == when
            for field in ("activation_date", "activation_date_state"):
                expected["task"][field] = observed["task"][field]
        else:
            expected["task"][key] = value
        assert expected == observed
    await call("things_update_task", {"id": project, "fields": {"title": "Outside fixture"}, "execution": "execute"},
               error="ITEM_KIND_UNSUPPORTED")


async def check_ordinary_move(run, call, source):
    await call("things_create_project", {"fields": run.fields["D"], "execution": "execute"})
    target = run.ledger.owned("A")[0]["native_id"]
    dest, _ = run.ledger.owned("D")
    read = {"id": target, "include_parent": True, "include_activation_date": True}
    before = await call("things_get_task", read)
    assert before["parent_context"] == {"project_id": source, "area_id": None}
    request = {"id": target, "fields": {"project_id": run.info["run_id"] + "-missing"}, "execution": "execute"}
    await call("things_update_task", request, error="DESTINATION_INELIGIBLE")
    baseline = run.capture()
    request["fields"]["project_id"] = dest["native_id"]
    try:
        result = await call("things_update_task", request)
    finally:
        # Even an unverified acknowledgment can follow an actual native move.
        _, row = run.observed("A")
        if row is not None and row["project"] == dest["native_id"]:
            run.ledger.record_verified_project_move("A", baseline, run.capture(moved_parent=dest))
    assert result["outcome"] == "verified" and result["id"] == target
    expected = {**before, "parent_context": {"project_id": dest["native_id"], "area_id": None}}
    assert (await call("things_get_task", read)) == expected


async def check_move(run, call, source_id):
    await call("things_create_project", {"fields": run.fields["D"], "execution": "execute"})
    dest, _ = run.ledger.owned("D")
    dest_id = dest["native_id"]
    target = run.ledger.owned("A")[0]["native_id"]
    args = {"id": target, "include_notes": True, "include_parent": True, "include_activation_date": True}
    before = await call("things_get_task", args)
    require(before["parent_context"]["project_id"] == source_id, "move source")
    plan = await call("things_prepare_manual_change", {
        "id": target, "operation": "move", "destination": {"kind": "project", "id": dest_id},
    })
    require(plan["outcome"] == "prepared" and plan["id"] == target, "movement plan")
    capture = run.capture()
    run.native("A", "move_project", dest_id)
    after = await call("things_get_task", args)
    require(after["parent_context"] == {"project_id": dest_id, "area_id": None}, "move destination")
    run.ledger.record_verified_project_move("A", capture, run.capture(moved_parent=dest))
    require(before["task"] == after["task"], "move field preservation")
    receipt = await call("things_verify_manual_change", {"session_id": plan["session_id"]})
    require(receipt["outcome"] == "verified" and receipt["placement_verified"] and receipt["content_fields_preserved"],
            "manual move receipt")
    print("project movement verified in the production manual handoff and independent readback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--run", type=Path, help="Private ledger root for one new fixture run.")
    modes.add_argument("--server", type=Path, help=argparse.SUPPRESS)
    modes.add_argument("--cleanup", type=Path, help="Reconcile an existing fixture ledger without rerunning creation.")
    parser.add_argument("--deadline-probe", action="store_true", help="With --run, create one project and one task for the deadline probe.")
    parser.add_argument("--move-probe", action="store_true", help="With --run, use two projects and one task for movement validation.")
    parser.add_argument("--ordinary-probe", action="store_true", help="Exercise production ordinary-task edits through scoped stdio.")
    args = parser.parse_args()
    if (args.deadline_probe or args.move_probe) and not args.run:
        parser.error("Probe options require --run.")
    if args.ordinary_probe and not (args.run or args.server):
        parser.error("Ordinary probe requires --run.")
    os.umask(0o077)
    if args.server:
        policy = WritePolicy(True)
        service = ThingsService if args.ordinary_probe else FixtureService
        anyio.run(serve, service(FixtureAdapter(FixtureRun(FixtureLedger(args.server)), policy), policy))
    elif args.cleanup:
        remaining = FixtureRun(FixtureLedger(args.cleanup)).cleanup()
        print("cleanup preview", remaining)
    else:
        NativeObserver.local()
        ledger = FixtureLedger.create(args.run, ObservationSource("local-personal", CAMPAIGN_SOURCE, "manual-1"), "personal")
        run = FixtureRun(ledger)
        print("ledger", ledger.path, flush=True)
        try:
            anyio.run(exercise, run, args.deadline_probe, args.move_probe, args.ordinary_probe)
        finally:
            remaining = run.cleanup()
            print("cleanup preview", remaining)
    if not args.server and any(item["state"] != "closed" for item in remaining):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
