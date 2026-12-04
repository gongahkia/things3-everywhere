# Fresh registered Tranche 35 acceptance prompt

Finish active handoffs, exit the older CLI and start a new client from the checkout:
`THINGS_ALLOW_WRITES=false codex --no-daemon`. Do not change registration.
Then paste this prompt:

---

Perform fresh **registered Things3 Everywhere Tranche 35 acceptance**. Read the
repository instructions, `docs/tranche-35-report.md`, `docs/release-readiness.md`
and `.local/tranche35/declarations.json`. This authorizes read-only inspection,
creation previews and verification of disabled-write rejection only. No Things
mutation, navigation, callback receiver, registration change, persistent writes,
private database access, process killing, publication or new implementation.

1. Inspect actual registered tool definitions. Call `things_server_info` twice.
   Require `tranche34.0`, 22 public tools, 60 operation descriptors, writes disabled,
   stable instance/start identity and no unexpected active handoffs. Require a
   server start after the final Tranche 35 implementation time recorded in the
   report. The unchanged public schema alone does not prove updated code loaded.
   Stop on a stale client or enabled writes. Never infer loaded-code identity
   from disk hashes or absence of on-disk drift.
2. Compare exact names, descriptions, input schemas, available raw annotations
   and operation descriptors against the canonical current manifest. Use standard
   MCP tools/list serialization on the actual connection when accessible. If the
   connector hides fields, disclose that gap. A separate process launched using
   registered configuration is standalone evidence only. Do not fabricate an old
   registered manifest; historical source golden contracts are separate evidence.
3. Confirm startup has no Shortcuts/user-authored automation, Cloud credentials,
   private database, helper app or background-service dependency. Diagnostics must
   contain no task content, private paths, credentials or callback secrets. Health
   must not launch Things or request TCC consent; do not reset permissions.
4. Run a bounded explicit Inbox query with `include_notes=false`. Record candidates,
   matches/page counts, completeness and non-atomic consistency. No global or
   omitted scope. A small already-known project scope may also be read; no crawl.
5. Resolve the previously accepted exact tag supplied in the user/context. Verify
   ID, genuine `tstg`, one application-tag membership, observed name and parent.
   Run `things_tag_usage` for explicit Inbox, first with default summary. Verify
   no item list by default, no notes/titles, no UI action/mutation, distinct
   candidate/observed/filtered/page counts and scoped completeness. Do not claim
   global counts, inheritance provenance or Things UI-filter equivalence. If no
   known tag fixture is available, mark that control incomplete without creating one.
6. If a naturally available small positive tagged scope exists, request
   `include_items=true,page_size=1`, continue with identical original arguments and
   next_cursor, then verify replay rejection. Otherwise retain synthetic evidence
   and mark live positive/cursor coverage unavailable. Never tag/create a fixture.
7. Test mismatched `expected_tag_name`: require `TAG_CHANGED` without usage counts;
   re-read the original tag unchanged. Missing/invalid scope, unknown tag,
   unsupported hierarchy/notes arguments, oversized page and malformed cursor must
   fail explicitly. A verified project supplied as tag_id may return `NOT_FOUND`
   because it is absent from application tags; do not call this distinct wrong-kind
   classification or infer deletion/sync causation from missing historical objects.
8. Preview task, project, Area, tag and small task-batch creation with explicit
   `execution="preview"`, unique proposed titles and no real dispatch. Optionally
   preview a project destination or project-in-Area using a known real ID. Verify
   no callback, mutation or navigation. Do not reveal manual handoffs or call show.
9. Only after both diagnostics confirm writes false, submit otherwise valid
   synthetic proposed creation fields with explicit execution to verify `READ_ONLY`
   rejection before dispatch. Stop before doing this if writes are enabled. Never
   opt into writes. Retain `RECURRENCE_UNSAFE` and `SCHEDULING_UNVERIFIED`; gate order
   may return READ_ONLY first. No real creation is authorized even if a guard fails.
10. Report source-ready, install-ready, registered-ready, live read-ready,
    historical live write-verified and release-ready separately. Disclose every
    failed/skipped/unavailable check, connector boundary, missing natural fixture,
    permission/architecture limitation and licensing blocker. Historical receipts
    are not evidence of a new creation.

Return exact runtime identity/schema/counts, declaration evidence, read/preview/
rejection outcomes and limitations. Confirm zero Things mutations, zero navigation,
zero callback receivers and zero registration changes. Stop after acceptance.
