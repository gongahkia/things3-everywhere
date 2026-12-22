"""File-only test fixture ledger. Callers supply evidence; this module cannot mutate Things."""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .observation import NativeRef, ObservationSource
from .validation import text


APPLICATION_ID = 0x5433464C
SCHEMA = f"""
PRAGMA application_id={APPLICATION_ID};
CREATE TABLE run (id TEXT PRIMARY KEY, source TEXT NOT NULL, mode TEXT NOT NULL);
CREATE TABLE fixtures (
    label TEXT PRIMARY KEY, kind TEXT NOT NULL, parent TEXT, template TEXT,
    role TEXT NOT NULL, ref TEXT UNIQUE, state TEXT NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending','owned','not_created','disputed'))
);
CREATE TABLE receipts (
    label TEXT NOT NULL REFERENCES fixtures(label), payload TEXT NOT NULL,
    candidate TEXT, disputed INTEGER NOT NULL, PRIMARY KEY (label, payload)
);
CREATE TABLE cleanup (
    ref TEXT NOT NULL REFERENCES fixtures(ref), action TEXT NOT NULL, attempt TEXT NOT NULL UNIQUE,
    before TEXT NOT NULL, after TEXT, PRIMARY KEY (ref, action)
);
CREATE TABLE cleanup_checks (
    attempt TEXT NOT NULL REFERENCES cleanup(attempt), evidence TEXT NOT NULL,
    PRIMARY KEY (attempt, evidence)
);
CREATE TABLE verified_moves (
    ref TEXT NOT NULL REFERENCES fixtures(ref), before TEXT NOT NULL, after TEXT NOT NULL
);
"""
PARENTS = {
    "area": (None,), "project": (None, "area"), "heading": ("project",),
    "task": (None, "area", "project", "heading"), "checklist_item": ("task",),
}
MODES = ("synthetic", "disposable", "personal")
ROLES = ("ordinary", "template", "occurrence", "unknown")
CONTAINERS = {"area", "project", "heading", "task"}
SCOPES = {"active", "logbook", "repeating"}
STOP = "pause_recurrence"
REMOVE = "move_to_trash"
REVIEWED_REMOVE = "reviewed_move_to_trash"
CAMPAIGN_SOURCE = "local-campaign"
CALLBACK_METHOD = "correlated_things_url_callback"
READBACK_METHOD = "verified_creation_readback"


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class FixtureRef:
    kind: str
    native_id: str

    def __post_init__(self):
        if self.kind == "checklist_item":
            text(self.native_id, "checklist native ID", 128, nonempty=True)
        else:
            NativeRef(self.kind, self.native_id)
        _require(self.kind in PARENTS, "Unsupported fixture kind.")

    @property
    def key(self):
        return _json(asdict(self))


def _ref(value):
    return FixtureRef(**value).key if value is not None else None


def _row_ref(value):
    return json.loads(value) if value is not None else None


class FixtureLedger:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @classmethod
    def create(cls, root, source: ObservationSource, mode):
        """Create a private, new per-run directory. Keep fixture files beside the ledger."""
        _require(mode in MODES, "Invalid fixture mode.")
        run_id = "m6a-" + uuid4().hex
        folder = Path(root) / run_id
        folder.mkdir(mode=0o700)
        ledger = cls(folder / "fixtures.sqlite3")
        with closing(sqlite3.connect(ledger.path)) as db, db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO run VALUES (?,?,?)", (run_id, _json(asdict(source)), mode))
        return ledger

    @contextmanager
    def _transaction(self, write=False):
        db = sqlite3.connect(self.path.as_uri() + ("?mode=rw" if write else "?mode=ro"),
                             uri=True, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            _require(db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID,
                     "Expected a fixture ledger file.")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def info(self):
        with self._transaction() as db:
            return self._info(db)

    @staticmethod
    def _info(db):
        row = db.execute("SELECT * FROM run").fetchone()
        return {"run_id": row["id"], "source": json.loads(row["source"]), "mode": row["mode"]}

    def prepare(self, label, kind, *, parent=None, template=None, role="ordinary", personal_recurrence_review=None):
        """Commit an intent before creation or any action that may generate a copy."""
        text(label, "fixture label", 128, nonempty=True)
        _require(kind in PARENTS and role in ROLES, "Unsupported fixture kind or role.")
        parent_key, template_key = _ref(parent), _ref(template)
        _require((parent["kind"] if parent is not None else None) in PARENTS[kind],
                 "Invalid fixture parent kind.")
        _require((role == "occurrence") == (template is not None) and
                 (template is None or template["kind"] == kind) and
                 (role == "ordinary" or kind in ("task", "project")), "Invalid recurrence fixture.")
        if personal_recurrence_review is not None:
            text(personal_recurrence_review, "personal recurrence review", 2000, nonempty=True)
        with self._transaction(write=True) as db:
            needs_review = self._info(db)["mode"] == "personal" and role != "ordinary"
            _require(needs_review == (personal_recurrence_review is not None),
                     "Personal recurrence fixtures require a recorded bounded-run review.")
            for relation in (parent_key, template_key):
                if relation is not None:
                    row = db.execute("SELECT * FROM fixtures WHERE ref=? AND state='owned'", (relation,)).fetchone()
                    _require(row is not None and self._owned(db, row), "Fixture parent or template must be recorded as owned.")
                    _require(relation != template_key or row["role"] == "template", "Invalid template reference.")
            db.execute("INSERT INTO fixtures (label,kind,parent,template,role) VALUES (?,?,?,?,?)",
                       (label, kind, parent_key, template_key, role))
            if needs_review:
                db.execute("INSERT INTO receipts VALUES (?,?,NULL,0)", (label, _json({
                    "outcome": "ambiguous", "ref": None,
                    "evidence": {"personal_recurrence_review": personal_recurrence_review},
                })))

    def receipt(self, label, outcome, evidence, *, ref=None):
        """Keep ambiguous receipts and explicit later evidence under the original intent."""
        _require(outcome in ("confirmed", "ambiguous", "not_created") and type(evidence) is dict and evidence,
                 "Expected a creation outcome and recorded evidence.")
        _require(outcome != "confirmed" or ref is not None, "A confirmed creation needs an exact ID.")
        _require(outcome != "not_created" or ref is None, "A not-created receipt cannot claim an ID.")
        key = _ref(ref)
        payload = _json({"outcome": outcome, "evidence": evidence, "ref": ref})
        with self._transaction(write=True) as db:
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(row is not None, "Unknown creation intent.")
            if db.execute("SELECT 1 FROM receipts WHERE label=? AND payload=?", (label, payload)).fetchone():
                return row["state"]
            other = key is not None and db.execute("SELECT 1 FROM fixtures WHERE ref=? AND label<>?",
                                                   (key, label)).fetchone()
            disputed = (row["state"] == "disputed" or bool(other)
                        or (ref is not None and ref["kind"] != row["kind"])
                        or (row["ref"] is not None and (outcome == "not_created" or key not in (None, row["ref"])))
                        or (outcome != "not_created" and row["state"] == "not_created"))
            db.execute("INSERT INTO receipts VALUES (?,?,?,?)", (label, payload, key, int(disputed)))
            if disputed:
                db.execute("UPDATE fixtures SET state='disputed' WHERE label=?", (label,))
            elif outcome == "confirmed":
                db.execute("UPDATE fixtures SET state='owned', ref=? WHERE label=?", (key, label))
            elif outcome == "not_created":
                db.execute("UPDATE fixtures SET state='not_created' WHERE label=?", (label,))
            return db.execute("SELECT state FROM fixtures WHERE label=?", (label,)).fetchone()[0]

    def records(self, *, owned_only=False):
        """Return the durable receipt and attempt history for local review."""
        with self._transaction() as db:
            fixtures = []
            for row in db.execute("SELECT * FROM fixtures ORDER BY label"):
                if owned_only and not self._owned(db, row):
                    continue
                record = dict(row)
                for field in ("ref", "parent", "template"):
                    record[field] = _row_ref(record[field])
                record["receipts"] = [json.loads(entry[0]) for entry in db.execute(
                    "SELECT payload FROM receipts WHERE label=? ORDER BY rowid", (row["label"],))]
                record["cleanup"] = [{
                    "action": entry["action"], "attempt": entry["attempt"],
                    "before": json.loads(entry["before"]),
                    "verified": json.loads(entry["after"]) if entry["after"] is not None else None,
                    "checks": [json.loads(check[0]) for check in db.execute(
                        "SELECT evidence FROM cleanup_checks WHERE attempt=? ORDER BY rowid", (entry["attempt"],)
                    )],
                } for entry in db.execute("SELECT * FROM cleanup WHERE ref=? ORDER BY rowid", (row["ref"],))]
                fixtures.append(record)
            return {**self._info(db), "fixtures": fixtures}

    def owned(self, label):
        """Return an undisputed typed identity and its recorded parent."""
        with self._transaction() as db:
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(row is not None and self._owned(db, row), "Fixture ownership is unresolved.")
            return _row_ref(row["ref"]), _row_ref(row["parent"])

    def preview(self, capture):
        with self._transaction() as db:
            items = self._capture(db, capture)
            return self._plan(db, items)

    def record_verified_occurrence_link(self, label, ref, template, evidence):
        """Record a converted fixture that retained its ID as a generated copy."""
        key, template_key = _ref(ref), _ref(template)
        _require(type(evidence) is dict and evidence, "Exact native link evidence is required.")
        payload = _json({"outcome": "confirmed", "ref": ref, "evidence": evidence})
        with self._transaction(write=True) as db:
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            owner = db.execute("SELECT * FROM fixtures WHERE ref=?", (template_key,)).fetchone()
            _require(row is not None and row["ref"] == key and row["role"] == "ordinary" and self._owned(db, row)
                     and owner is not None and owner["role"] == "template" and owner["kind"] == row["kind"]
                     and self._owned(db, owner), "Both original and template must be exact owned fixtures.")
            _require(not db.execute("SELECT 1 FROM cleanup WHERE ref IN (?,?)", (key, template_key)).fetchone(),
                     "Reconcile earlier cleanup before changing the recorded native relationship.")
            db.execute("INSERT INTO receipts VALUES (?,?,?,0)", (label, payload, key))
            db.execute("UPDATE fixtures SET role='occurrence',template=? WHERE label=?", (template_key, label))

    def record_verified_project_move(self, label, before, after):
        """Advance the cleanup parent only after both typed fixture locations agree."""
        with self._transaction(write=True) as db:
            old, new = self._capture(db, before), self._capture(db, after)
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(before["capture_id"] != after["capture_id"] and row is not None
                     and self._owned(db, row) and row["kind"] == "task" and row["role"] == "ordinary"
                     and row["ref"] in old and row["ref"] in new
                     and _present(old[row["ref"]], row), "An owned source task and fresh captures are required.")
            target = new[row["ref"]]
            _require(not db.execute("SELECT 1 FROM cleanup WHERE ref=?", (row["ref"],)).fetchone(),
                     "A cleanup attempt is already journaled for this task.")
            parent_key = _ref(target["parent"])
            _require(parent_key is not None and parent_key != row["parent"], "The destination must differ.")
            for key, items in ((row["parent"], old), (parent_key, new)):
                parent = db.execute("SELECT * FROM fixtures WHERE ref=?", (key,)).fetchone()
                _require(parent is not None and parent["kind"] == "project" and parent["role"] == "ordinary"
                         and self._owned(db, parent) and key in items and _present(items[key], parent),
                         "Both projects must be positively identified owned fixtures.")
            _require(_present(target, {**dict(row), "parent": parent_key}), "Destination placement is unverified.")
            db.execute("INSERT INTO verified_moves VALUES (?,?,?)", (row["ref"], _json(before), _json(after)))
            db.execute("UPDATE fixtures SET parent=? WHERE label=?", (parent_key, label))

    def begin(self, label, action, capture):
        """Journal one possibly dispatched step. A replay is never a second handoff."""
        with self._transaction(write=True) as db:
            items = self._capture(db, capture)
            entry = db.execute("SELECT ref FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(entry is not None and entry["ref"] is not None, "Fixture has no exact identity.")
            old = db.execute("SELECT attempt,after FROM cleanup WHERE ref=? AND action=?",
                             (entry["ref"], action)).fetchone()
            if old:
                return {"attempt": old["attempt"], "state": "verified" if old["after"] else "uncertain", "new": False}
            plan = next(item for item in self._plan(db, items) if item["label"] == label)
            _require(plan["state"] == "candidate" and plan["action"] == action, "Cleanup step is blocked.")
            attempt = uuid4().hex
            db.execute("INSERT INTO cleanup VALUES (?,?,?,?,NULL)", (entry["ref"], action, attempt, _json(capture)))
            return {"attempt": attempt, "state": "uncertain", "new": True}

    def verify(self, attempt, capture):
        """Resolve a possible dispatch only by independently checking its intended result."""
        with self._transaction(write=True) as db:
            items = self._capture(db, capture)
            row = db.execute("SELECT * FROM cleanup WHERE attempt=?", (attempt,)).fetchone()
            _require(row is not None, "Unknown cleanup attempt.")
            if row["after"] is not None:
                return "verified"
            if row["action"] == REMOVE and db.execute(
                "SELECT 1 FROM cleanup WHERE ref=? AND action=?", (row["ref"], REVIEWED_REMOVE)
            ).fetchone():
                # A later reviewed dispatch can account for the absence.
                return "uncertain"
            fixture = db.execute("SELECT * FROM fixtures WHERE ref=?", (row["ref"],)).fetchone()
            item = items.get(row["ref"])
            if json.loads(row["before"])["capture_id"] == capture["capture_id"]:
                return "uncertain"
            payload = _json(capture)
            db.execute("INSERT OR IGNORE INTO cleanup_checks VALUES (?,?)", (attempt, payload))
            if not item or not self._owned(db, fixture):
                return "uncertain"
            if row["action"] == STOP:
                verified = _present(item, fixture) and item["generation"] == "paused"
            else:
                verified = _absent(item, fixture)
            if not verified:
                return "uncertain"
            db.execute("UPDATE cleanup SET after=? WHERE attempt=?", (payload, attempt))
            return "verified"

    def begin_reviewed_removal(self, label, previous_attempt, capture, *, ref, approval):
        """Journal a newly authorized action without rewriting the earlier attempt."""
        text(approval, "explicit operator authorization", 500, nonempty=True)
        with self._transaction(write=True) as db:
            items = self._capture(db, capture)
            key = _ref(ref)
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(row is not None and row["ref"] == key and self._owned(db, row)
                     and row["kind"] == "task" and row["role"] == "ordinary", "Reviewed fixture identity differs.")
            prior = db.execute("SELECT * FROM cleanup WHERE attempt=? AND ref=? AND action=?",
                               (previous_attempt, key, REMOVE)).fetchone()
            _require(prior is not None and prior["after"] is None
                     and capture["capture_id"] != json.loads(prior["before"])["capture_id"]
                     and db.execute("SELECT 1 FROM cleanup_checks WHERE attempt=?", (previous_attempt,)).fetchone(),
                     "A reconciled but unverified earlier attempt is required.")
            existing = db.execute("SELECT attempt,after FROM cleanup WHERE ref=? AND action=?",
                                  (key, REVIEWED_REMOVE)).fetchone()
            if existing:
                return {"attempt": existing["attempt"], "state": "verified" if existing["after"] else "uncertain", "new": False}
            plan = next(entry for entry in self._plan(db, items, reviewed_key=key) if entry["label"] == label)
            _require(plan["state"] == "candidate" and plan["action"] == REMOVE, "Reviewed cleanup is blocked.")
            attempt = uuid4().hex
            before = {**capture, "review": {"previous_attempt": previous_attempt, "ref": ref, "approval": approval}}
            db.execute("INSERT INTO cleanup VALUES (?,?,?,?,NULL)", (key, REVIEWED_REMOVE, attempt, _json(before)))
            return {"attempt": attempt, "state": "uncertain", "new": True}

    def record_absent(self, label, capture):
        """Record a confirmed absence when there was no cleanup dispatch."""
        with self._transaction(write=True) as db:
            items = self._capture(db, capture)
            row = db.execute("SELECT * FROM fixtures WHERE label=?", (label,)).fetchone()
            _require(row is not None and self._owned(db, row) and row["ref"] in items
                     and _absent(items[row["ref"]], row), "Exact absence evidence is required.")
            _require(not db.execute("SELECT 1 FROM cleanup WHERE ref=? AND after IS NULL",
                                    (row["ref"],)).fetchone(), "Reconcile the pending attempt first.")
            db.execute("INSERT OR IGNORE INTO cleanup VALUES (?,?,?,?,?)",
                       (row["ref"], "observed_absent", uuid4().hex, _json(capture), _json(capture)))

    def _capture(self, db, capture):
        info = self._info(db)
        _require(capture["run_id"] == info["run_id"] and capture["source"] == info["source"],
                 "Capture must belong to this run and source epoch.")
        text(capture["capture_id"], "capture ID", 128, nonempty=True)
        _require(type(capture["items"]) is list, "Expected an array of exact fixture observations.")
        items = {}
        for item in capture["items"]:
            key = _ref(item["ref"])
            scopes = item["scopes"]
            _require(key is not None and key not in items and isinstance(scopes, dict)
                     and set(scopes) <= SCOPES and set(scopes.values()) <= {"present", "absent", "unavailable"},
                     "Invalid or duplicate cleanup evidence.")
            _require(type(item["identity_verified"]) is bool and
                     item["role"] in (*ROLES, None) and item["generation"] in (None, "active", "paused"),
                     "Invalid cleanup identity or recurrence evidence.")
            _require(item.get("status") in (None, "open", "completed", "canceled"), "Invalid fixture status.")
            for field in ("children", "generated"):
                refs = item[field]
                if refs is not None:
                    _require(type(refs) is list, "Expected a collection array or unknown coverage.")
                    keys = [_ref(ref) for ref in refs]
                    _require(None not in keys and key not in keys and len(set(keys)) == len(keys),
                             "Invalid collection coverage evidence.")
            _ref(item["parent"])
            _ref(item["template"])
            items[key] = item
        return items

    def _owned(self, db, row):
        if row["state"] != "owned" or db.execute(
                "SELECT 1 FROM receipts WHERE candidate=? AND (disputed OR label<>?)",
                (row["ref"], row["label"])).fetchone():
            return False
        info = self._info(db)
        if info["mode"] != "personal" or info["source"]["source_id"] != CAMPAIGN_SOURCE:
            return True
        # older campaigns recorded the callback alone as owned. Require both receipts
        # for the same typed ID in the transaction that plans or authorizes cleanup.
        ref = _row_ref(row["ref"])
        receipts = [json.loads(r["payload"]) for r in db.execute(
            "SELECT payload FROM receipts WHERE label=? ORDER BY rowid", (row["label"],))]
        return [(r["outcome"], r["evidence"].get("method"), r["ref"]) for r in receipts] == [
            ("ambiguous", CALLBACK_METHOD, ref), ("confirmed", READBACK_METHOD, ref)]

    def _plan(self, db, items, reviewed_key=None):
        rows = list(db.execute("SELECT * FROM fixtures ORDER BY label"))
        owned = {row["ref"]: row for row in rows if self._owned(db, row)}
        attempts = {(row["ref"], row["action"]): row["after"] is not None
                    for row in db.execute("SELECT * FROM cleanup")}
        for key, action in list(attempts):
            if action == REVIEWED_REMOVE:
                attempts[key, REMOVE] = attempts[key, action]
        if reviewed_key is not None:
            attempts.pop((reviewed_key, REMOVE), None)
        results = []
        for row in rows:
            key = row["ref"]
            state, detail = _decision(row, key, items, owned, rows, attempts)
            result = {"label": row["label"], "ref": _row_ref(key), "state": state}
            result["action" if state == "candidate" else "reason"] = detail
            results.append(result)
        return results


def _scopes(row):
    return ("active", "logbook", "repeating") if row["role"] != "ordinary" else ("active", "logbook")


def _absent(item, row):
    return all(item["scopes"].get(scope) == "absent" for scope in _scopes(row))


def _present(item, row):
    states = [item["scopes"].get(scope) for scope in _scopes(row)]
    return (states.count("present") == 1 and all(state in ("present", "absent") for state in states)
            and item["identity_verified"] and _ref(item["parent"]) == row["parent"]
            and _ref(item["template"]) == row["template"] and item["role"] == row["role"])


def _decision(row, key, items, owned, rows, attempts):
    if row["state"] == "not_created":
        return "closed", "confirmed_not_created"
    if key not in owned:
        return "unresolved", "identity_or_creation_unresolved"
    item = items.get(key)
    if (key, REMOVE) in attempts:
        if attempts[key, REMOVE] and item and any(state == "present" for state in item["scopes"].values()):
            return "unresolved", "present_after_verified_cleanup"
        return ("closed", "verified_absent") if attempts[key, REMOVE] else ("unresolved", "cleanup_uncertain")
    if (key, "observed_absent") in attempts:
        if item and any(state == "present" for state in item["scopes"].values()):
            return "unresolved", "present_after_verified_cleanup"
        return "closed", "verified_absent"
    if (key, STOP) in attempts and not attempts[key, STOP]:
        return "unresolved", "pause_uncertain"
    if item is None:
        return "blocked", "exact_capture_required"
    if _absent(item, row):
        return "closed", "already_absent_in_capture"
    if row["role"] == "unknown" or not _present(item, row):
        return "blocked", "identity_scope_or_relationship_unverified"
    if not _ancestry_ready(row, items, owned, attempts):
        return "blocked", "parent_or_template_unverified"

    # Pausing a repeating project also needs evidence that its instance trees are fixture-owned.
    if row["role"] == "template":
        if item["generated"] is None:
            return "blocked", "generation_inventory_incomplete"
        generated = [_ref(ref) for ref in item["generated"]]
        if any(ref not in owned or owned[ref]["template"] != key for ref in generated):
            return "blocked", "unowned_generated_object"
        related = [child for child in rows if child["template"] == key and child["state"] != "not_created"]
        if any(child["ref"] not in generated and not _removed(child, items, owned, attempts) for child in related):
            return "blocked", "unresolved_generated_creation"
        if item["generation"] == "active":
            if any(not _owned_tree(ref, items, owned, rows, set()) for ref in [key, *generated]):
                return "blocked", "fixture_tree_not_verified"
            if (key, STOP) in attempts:
                return "blocked", "recurrence_became_active_again"
            return "candidate", STOP
        if item["generation"] != "paused":
            return "blocked", "recurrence_state_unavailable"
        if generated:
            return "blocked", "generated_objects_remaining"
    if row["kind"] in CONTAINERS:
        if item["children"] is None:
            return "blocked", "contents_incomplete"
        if any(_ref(child) not in owned for child in item["children"]):
            return "blocked", "foreign_or_unresolved_contents"
        if item["children"] or any(
            child["parent"] == key and child["state"] != "not_created"
            and not _removed(child, items, owned, attempts) for child in rows
        ):
            return "blocked", "owned_or_unresolved_children_remaining"
    if row["kind"] == "checklist_item":
        return "blocked", "checklist_requires_supported_manual_evidence"
    return "candidate", REMOVE


def _ancestry_ready(row, items, owned, attempts):
    # A child of a repeating project has no independent template pointer.
    while True:
        template = row["template"] or (row["ref"] if row["role"] == "template" else None)
        if template is not None and template != row["ref"]:
            item, owner = items.get(template), owned.get(template)
            if (not item or owner is None or not _present(item, owner) or item["generation"] != "paused"
                    or attempts.get((template, STOP)) is False):
                return False
        parent = row["parent"]
        if parent is None:
            return True
        row, item = owned.get(parent), items.get(parent)
        if (row is None or item is None or not _present(item, row)
                or (row["role"] == "template" and (
                    item["generation"] != "paused" or attempts.get((parent, STOP)) is False
                ))):
            return False


def _removed(row, items, owned, attempts):
    key = row["ref"]
    return bool(key in owned and attempts.get((key, REMOVE)) is not False
                and key in items and _absent(items[key], row))


def _owned_tree(key, items, owned, rows, visited):
    if key in visited or key not in owned or key not in items:
        return False
    row, item = owned[key], items[key]
    if not _present(item, row):
        return False
    if row["kind"] not in CONTAINERS:
        return True
    if item["children"] is None:
        return False
    children = {_ref(child) for child in item["children"]}
    if any(child["parent"] == key and child["state"] != "not_created" and child["ref"] not in children
           for child in rows):
        return False
    return all(child in owned and owned[child]["parent"] == key
               and _owned_tree(child, items, owned, rows, visited | {key}) for child in children)
