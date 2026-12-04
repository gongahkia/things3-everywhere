"""Validate and compare explicitly selected disposable Things evidence files offline."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from things3_everywhere.errors import BridgeError
from things3_everywhere.observation import NativeRef, ObservationSource, parse_observation


MAX_FILE_BYTES = 4_000_000
MAC_BATCH_LIMIT = 25
COMMON_FIELDS = ("title", "status", "deadline", "parent", "project", "checklist", "recurrence_role", "template")
RELATION_FIELDS = ("parent", "project", "template")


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


def _observed(value):
    return {"state": "observed", "value": value}


def _unavailable(reason):
    return {"state": "unavailable", "reason": reason}


def _normalize_task(entry):
    task = entry["task"]
    if entry["id"] != task["id"]:
        raise ValueError("Mac batch result and task IDs differ.")
    fields = {key: _observed(task[key]) for key in ("title", "status", "deadline", "tags")}
    fields.update(checklist=_unavailable("not_exposed_by_mac_adapter"),
                  recurrence_role=_unavailable("not_established_by_mac_adapter"))
    if "parent_context" in entry:
        parents = entry["parent_context"]
        project, area = parents["project_id"], parents["area_id"]
        if project is not None and area is not None:
            raise ValueError("Mac batch returned contradictory parent context.")
        fields["project"] = _observed({"kind": "project", "native_id": project} if project is not None else None)
        # The adapter sees the containing project but cannot distinguish a heading.
        if project is None:
            fields["parent"] = _observed({"kind": "area", "native_id": area} if area is not None else None)
        else:
            fields["parent"] = _unavailable("immediate_placement_unverified")
    return {"kind": "task", "native_id": task["id"], "fields": fields}


def normalize_mac_batch(raw, source, generation):
    """Project the existing CLI's exact-ID response, preserving its narrow coverage."""
    rows = raw["results"]
    if (raw["consistency"] != "bounded_non_atomic" or type(rows) is not list
            or not 1 <= len(rows) <= MAC_BATCH_LIMIT
            or type(raw["requested_count"]) is not int or raw["requested_count"] != len(rows)):
        raise ValueError("Expected an existing exact-ID Mac batch response.")
    ids = [NativeRef("task", entry["id"]) for entry in rows]
    if len(set(ids)) != len(ids) or any(
        entry["outcome"] not in ("found", "not_found", "unsupported_kind") for entry in rows
    ):
        raise ValueError("Invalid Mac batch identities or outcomes.")
    entities = [_normalize_task(entry) for entry in rows if entry["outcome"] == "found"]
    if type(raw["found_count"]) is not int or len(entities) != raw["found_count"]:
        raise ValueError("Mac batch count disagrees with its results.")
    scope = {"kind": "task", "filters": {}, "requested_limit": len(rows), "returned_count": len(entities),
             "coverage": "incomplete", "reason": "explicit_id_batch"}
    return parse_observation({"version": 1, **asdict(source), "generation": generation, "scope": scope,
                              "entities": entities, "producer_kind": "applescript"}).to_payload()


def _lookup(batch):
    return {entity.ref: entity for entity in batch.entities}


def _availability(field):
    if field is None:
        return "omitted"
    if field.state == "observed" and field.value is None:
        return "observed_absence"
    return field.state


def _field_states(phone, mac):
    result = {}
    for name in sorted(set(COMMON_FIELDS) | phone.fields.keys() | mac.fields.keys()):
        first, second = phone.fields.get(name), mac.fields.get(name)
        finding = "inconclusive"
        if first is not None and second is not None and first.state == second.state == "observed":
            equal = first.value == second.value
            if name in RELATION_FIELDS and isinstance(first.value, NativeRef) and isinstance(second.value, NativeRef):
                finding = "unverified_reference_agreement" if equal else "unverified_reference_difference"
            else:
                finding = "agreement" if equal else "disagreement"
        result[name] = {"iphone": _availability(first), "mac": _availability(second), "finding": finding}
    return result


def _lifecycle(previous, current):
    if previous.source != current.source or previous.generation >= current.generation:
        return {"finding": "inconclusive", "reason": "source_epoch_or_capture_order_mismatch"}
    earlier, later = _lookup(previous), _lookup(current)
    records = []
    for ref in sorted(earlier.keys() | later.keys(), key=lambda ref: (ref.kind, ref.native_id)):
        evidence = {"identity": asdict(ref)}
        if ref not in earlier or ref not in later:
            evidence["finding"] = "not_observed_before" if ref not in earlier else "not_observed_after"
        else:
            evidence["finding"] = "same_id_observed"
            for phase, row in (("before", earlier[ref]), ("after", later[ref])):
                status = row.fields.get("status")
                evidence[phase] = {"state": status.state if status is not None else "omitted"}
                if status is not None and status.state == "observed":
                    evidence[phase]["status"] = status.value
        records.append(evidence)
    return {"earlier_scope": previous.scope.to_payload(), "items": records}


def compare(phone, mac, *, pairs=(), phone_before=None, mac_before=None):
    if phone.source.library_id != mac.source.library_id or phone.source.source_id == mac.source.source_id:
        raise ValueError("Comparison requires two source IDs in the same fixture library.")
    iphone_rows, mac_rows = _lookup(phone), _lookup(mac)
    remaining_phone, remaining_mac = set(iphone_rows), set(mac_rows)
    phone_pairs, mac_pairs = set(), set()
    matches = []
    for kind, phone_id, mac_id in pairs:
        phone_ref, mac_ref = NativeRef(kind, phone_id), NativeRef(kind, mac_id)
        if phone_ref in phone_pairs or mac_ref in mac_pairs:
            raise ValueError("Operator pairs must be one-to-one.")
        phone_pairs.add(phone_ref)
        mac_pairs.add(mac_ref)
        matches.append((phone_ref, mac_ref, "operator_pair"))
    shared = (remaining_phone - phone_pairs) & (remaining_mac - mac_pairs)
    matches += [(ref, ref, "same_typed_id") for ref in sorted(shared, key=lambda ref: (ref.kind, ref.native_id))]
    findings = []
    for phone_ref, mac_ref, basis in matches:
        first, second = iphone_rows.get(phone_ref), mac_rows.get(mac_ref)
        remaining_phone.discard(phone_ref)
        remaining_mac.discard(mac_ref)
        finding = "inconclusive" if first is None or second is None else "candidate_only"
        findings.append({"iphone": asdict(phone_ref), "mac": asdict(mac_ref), "basis": basis, "finding": finding,
                         "same_raw_id": phone_ref == mac_ref, "fields": _field_states(first, second) if first and second else {},
                         "iphone_observed": first is not None, "mac_observed": second is not None})

    def unmatched(refs):
        return [asdict(ref) for ref in sorted(refs, key=lambda ref: (ref.kind, ref.native_id))]

    lifecycle = {}
    if phone_before is not None:
        lifecycle["iphone"] = _lifecycle(phone_before, phone)
    if mac_before is not None:
        lifecycle["mac"] = _lifecycle(mac_before, mac)
    return {"iphone": {"source": asdict(phone.source), "generation": phone.generation, "scope": phone.scope.to_payload()},
            "mac": {"source": asdict(mac.source), "generation": mac.generation, "scope": mac.scope.to_payload()},
            "pairs": findings, "observed_only_on_iphone": unmatched(remaining_phone),
            "observed_only_on_mac": unmatched(remaining_mac), "lifecycle": lifecycle,
            "limits": ["absence_from_capture_is_inconclusive", "candidate_pairs_require_native_confirmation",
                       "activation_dates_and_recurrence_require_separate_native_evidence"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    normalize = sub.add_parser("normalize-mac-batch", help="Read saved things_get_tasks JSON and emit a local v1 fixture.")
    normalize.add_argument("input", type=Path)
    normalize.add_argument("--library-id", required=True)
    normalize.add_argument("--generation", required=True, type=int)
    normalize.add_argument("--source-id", default="acceptance-mac")
    normalize.add_argument("--epoch", default="manual-1")
    comparison = sub.add_parser("compare", help="Compare two explicitly selected v1 fixture files.")
    comparison.add_argument("--iphone", required=True, type=Path)
    comparison.add_argument("--mac", required=True, type=Path)
    comparison.add_argument("--iphone-before", type=Path)
    comparison.add_argument("--mac-before", type=Path)
    comparison.add_argument("--pair", nargs=3, action="append", default=[], metavar=("KIND", "IPHONE_ID", "MAC_ID"))
    args = parser.parse_args()
    try:
        if args.action == "normalize-mac-batch":
            source = ObservationSource(args.library_id, args.source_id, args.epoch)
            result = normalize_mac_batch(read_json(args.input), source, args.generation)
        else:
            result = compare(parse_observation(read_json(args.iphone)), parse_observation(read_json(args.mac)),
                             pairs=args.pair,
                             phone_before=parse_observation(read_json(args.iphone_before)) if args.iphone_before else None,
                             mac_before=parse_observation(read_json(args.mac_before)) if args.mac_before else None)
    except (BridgeError, KeyError, TypeError, ValueError, OSError, RecursionError):
        parser.exit(2, "Invalid fixture files, provenance or pair selection. No comparison was emitted.\n")
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
