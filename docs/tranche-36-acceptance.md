# Fresh registered read-only acceptance

Source `tranche36.0`: 22 tools, 60 operation descriptors. The current connection
was observed running `tranche34.0` with source drift and cannot accept the new
projection. Do not treat the fresh standalone checker as registered acceptance.
Reconnect the existing configured MCP without changing global registration or
enabling writes. Existing release artifacts do not contain this tranche.

Use this prompt in a fresh Codex conversation, without prescribing tool choices:

```text
I want to test Things3 Everywhere for everyday use. Use the actual registered
Things3 Everywhere MCP. First verify that the runtime reports tranche36.0,
22 tools, 60 operation descriptors, disabled writes, stable instance identity
across two diagnostics calls, and no source drift. If it is stale, stop and
report that; do not change registration or restart the service yourself.

Then handle these requests naturally:
1. What's on my Today list?
2. What's in my Inbox?
3. How many open tasks are in each project?
4. List my Things tags.
5. Show the open tasks in one of those projects.
6. Preview adding "Test Things MCP integration" to Inbox. Do not create it.

Do not read task notes, mutate Things, navigate its UI, enable writes, or modify
repository or registration files. Reuse IDs already observed. Follow supported
bounded pagination when necessary and label incomplete results. Measure each
tool call and the combined workflow wall time. Report successful first-choice
selection, call count, unnecessary discovery, failed arguments, completeness,
response concision and any limitations. Do not retry an uncertain operation.
```

Acceptance evidence to record without task contents:

| Request | Expected successful first choice | Required evidence |
|---|---|---|
| Today | `things_today` | `include_notes=false`; actual native list; `has_more` |
| Inbox | `things_inbox` | notes omitted; empty is valid |
| Project counts | `things_list_collections` with project counts | exact project IDs/names; bounded complete counts; no child contents |
| Tags | `things_list_collections` for tags | bounded complete native tags |
| One project's tasks | `things_query_tasks` | observed exact project ID; open filter; no notes |
| Inbox preview | `things_create_task` with omitted destination | explicit preview; Inbox; `mutated=false`; no task ID |

The expected current-dataset application workflow is six calls, plus two
task-free diagnostic calls. More calls are valid when real pagination is
required. Do not require a particular current count or task title: the user may
change Things independently. Compare the selected project's count with its
complete scoped result, using pagination as necessary. Do not fetch all task
contents solely to validate every project in normal conversation.

Raw tools/list from the actual connection, if available, should match the
source declaration manifest, including descriptions, input schemas and
annotations. If only model-facing declarations are accessible, report that
limitation separately; disk hashes alone do not prove loaded-code equivalence.

Source-only reproducible commands:

```sh
.venv/bin/python scripts/check_everyday.py --fake
.venv/bin/python scripts/check_everyday.py --live-read-only --compare-scoped --output .local/ux-performance/everyday-live.json
.venv/bin/python scripts/benchmark_projects.py --live-read-only --summary-only --profile --repeats 3 --output .local/ux-performance/optimized.json
```

These explicit live commands never request notes or dispatch writes. The
six-request checker requires at most 100 projects/tags and at most 100 open
tasks in each compared project; it fails rather than presenting truncated
comparisons as complete. They are scripted tool-selection checks, not an
independent natural-language model test. After registered acceptance succeeds,
rebuild and separately revalidate the v0.1.0 candidate. Do not publish it here.
