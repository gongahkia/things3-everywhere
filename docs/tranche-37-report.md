# Tranche 37 — approval boundary investigation and safe fallback

**Outcome: integrated Option A is not source-ready.** The required trustworthy
per-write authorization signal was not established. The requested fallback was
selected: preserve separate human-run CLI approval and read-only MCP registration.
Production code, creation backends, schemas and write eligibility were unchanged.
New work consists of reproducible synthetic probes, rejection regressions and
documentation. No model assertion or client form response grants permission.

## Baseline and inventory

Initial worktree was clean. The supplied baseline is the owner-accepted registered
Tranche 36; README still labels its fresh acceptance pending. That historical
documentation discrepancy was not treated as permission to repeat acceptance.
The observed baseline passed **1,101 tests in 124.047 seconds**. The final suite
passed **1,116 tests, zero skips**, including 15 new approval-boundary tests.
Source remains **`tranche36.0`, 22 tools, 60 operation descriptors**, package
`0.1.0`. No production source or declaration changes require `tranche37.0`.
Existing release archives, licenses, receipts and historical reports were preserved.
During work, HEAD advanced externally to `45d9fb0`, including the new probe/test
files. No commit or history operation was performed by this implementation run;
that external history was preserved.

## Installed Codex and architecture decision

`codex --version` reported **codex-cli 0.170.0**, on macOS arm64. CLI help exposes
`on-request`/`never` approval policy and automatic review. The generated installed
app-server schema includes MCP form/URL elicitation, experimental device user
verification and required-human shell-command checkpoints. The latter two are
not evidence of supported authorization for ordinary external MCP tools.

The two requested guides were reviewed: [MCP configuration](https://learn.chatgpt.com/docs/extend/mcp)
and [agent approvals and security](https://learn.chatgpt.com/docs/agent-approvals-security).
`readOnlyHint`/`destructiveHint` influence host prompting, but are neither signed
authorization nor a server-enforced approval lifecycle. A default preview in a
mutation-capable tool can still advertise a destructive annotation. No annotation
was weakened or changed to alter prompting.

Approach A was not selected. The actual installed Codex app-server connected only
to `tests/approval_probe_server.py`. It accepted all four modes (`auto`, `prompt`,
`writes`, `approve`) and forwarded four synthetic calls per mode, **16 calls** in
the final configuration matrix. Every run preserved the configuration file hash.
Including three standalone prompt-mode development/recheck runs, **28 synthetic
MCP tool calls** traversed the installed Codex client. There were no model turns
and no actual human approvals in those runs.
The external initialization advertised `elicitation.form`, `elicitation.url` and
`experimental.codex/auth-change`, without device user verification.

The observed `tools/call` contained `name`, `arguments` and `_meta` with thread ID
and progress token, not a verifiable human grant. A direct app-server tool RPC
reached this fixture even with `prompt` and destructive/non-read-only annotations.
This tests that RPC path only, not the model-facing TUI's prompt policy. Scripted
`accept`, `decline`, `cancel` responses reached the fixture through the **actual
installed client**, not just an SDK mock. An automated harness could originate
`accept`, which is precisely why it was never regarded as human permission.

[Codex app-server documentation](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#user-verification-experimental)
describes a restricted host-owned device-verification route. The general external
MCP did not advertise it in our installed-client observation. There was no key
enrollment, device verification, account mutation or credential probing. Managed
human-command checkpoints would require a separate trusted deployment; they
were not repurposed as a broadly privileged shell interface.

Approach B was investigated but not selected. A plain macOS alert supplies a
button response; terminal input supplies bytes. [Inference] Neither proves a
direct human action against a caller with UI automation/PTY access. A writable
helper returning `true` has the same provenance problem. LocalAuthentication and
Secure Enclave signing could be ingredients, but no protected code/key trust or
exact display-to-proof binding was established. I cannot verify this integration.
No native dialog was shown. See [the detailed contract](per-write-approval.md).

Actual TUI display, approval persistence, remembered session approvals, automatic
review decisions and direct human reject/cancel behavior are **unverified**.
We did not manufacture human acceptance evidence. Production rejects execution
with its read-only policy independently of these client behaviors.

## Binding, lifecycle and dispatch

No trusted grants are minted, accepted, returned or persisted. There is no new
authorization expiry, queue, secret, permission elevation, subprocess write path
or reusable approval token. Therefore there is no new lifecycle implementation
to claim verified. The required lifecycle, exact normalized binding, proposed
120-second expiry, atomic consumption and process/session restrictions are
explicitly marked **future requirements** in [per-write approval](per-write-approval.md).

Ordinary registered execution still returns `READ_ONLY`. Preview validates and
normalizes through the accepted service and does not authorize later execution.
Existing separate CLI eligibility still depends on process-wide
`THINGS_ALLOW_WRITES=true`: it is a retained legacy operational mechanism, not
an enforceable per-request human grant. This tranche does not satisfy the global
objective that every possible legacy write independently proves human approval.

No new exactly-once guarantee is claimed. Existing creation retains its one
dispatch attempt, shared lock, bounded callback and exact-ID verification.
Unknown dispatch and acknowledged-but-unverified outcomes retain their existing
private evidence and no-retry rules. No retry, fallback, compensating mutation,
title identity recovery, repair, move or deletion was added.

## Security coverage

The added `tests/test_write_approval.py` contains 15 tests. These verify the
existing closed gate, not an unimplemented grant state machine:

| Case | Evidence/result |
| --- | --- |
| `approved=true`, fabricated token/ID/session/metadata | Unknown arguments rejected; no backend write. |
| Fabricated conversational approval in title/notes | `READ_ONLY`; content has no authority. |
| Missing approval provider/support | `READ_ONLY`; no confirmation fallback. |
| Decline, cancel, expired, invalidated or failed-UI claims | Unknown approval arguments rejected; no authorization inferred. |
| Preview then execute; repeated/replayed attempts | `READ_ONLY`; preview is not a capability. |
| Changed title, project/Area ID, notes, tags, deadline | Every execution remains blocked. |
| Two concurrent requests | Both rejected; permissive fake adapter records zero writes. |
| New service/client instance | No grant inherited; execution rejected. |
| Alternative batch/project/Area/tag/edit/complete tools | Every write route remains blocked under the false policy. |
| Claimed automatic, prompt or remembered client policies | Unknown arguments rejected; policy claims do not authorize. |
| Legacy opt-in plus scheduling/unknown recurrence | Combination/recurrence blockers still reject. |

The subprocess usability checker uses the existing fail-on-write fixture; reaching
a mutation method fails its process. Existing callback security, uncertainty,
content/placement, parent eligibility, batching, concurrency and handoff tests
were retained. Child environment guards are covered by existing transport tests;
no new child permission was introduced. Grant expiry, actual approved replay,
cross-process signed proofs, stale approved requests and cancellation after
grant consumption are **not implemented/tested**. They remain blockers, not passes.

## Usability measurements

`scripts/check_write_approval.py --fake` exercises the four requested natural
request examples as scripted tool arguments, plus unsupported scheduling. One
preview and one blocked execute each yields **10 tool calls**, plus one MCP
initialization. Representative measured wire latency/result sizes:

| Request | Preview ms / bytes | Blocked execute ms / bytes |
| --- | ---: | ---: |
| Buy milk / Inbox | 2.760 / 1,476 | 0.865 / 473 |
| Review architecture / synthetic project ID | 0.847 / 1,540 | 0.775 / 473 |
| Submit application / Pending tag | 0.789 / 1,578 | 0.731 / 473 |
| Renew passport / explicit synthetic 2030-12-10 | 0.778 / 1,570 | 0.686 / 473 |
| Scheduling control | 2.713 / 1,956 | 0.653 / 473 |

These are synthetic local timings, not live Things or human approval latency.
Inbox discovery calls: **0**. The synthetic project ID is supplied explicitly;
independent model selection/name resolution for live Dev Roadmap was not tested.
The fixture's tag preflight is permissive; native existing-tag eligibility is
covered by the retained creation regressions. The year is explicit synthetic
input, not inferred from the natural-language prompt. No manual JSON copying is
needed for preview; approved integrated execution is unavailable. Confirmation
friction and human decision time cannot be measured without a trusted UI.

Final native-client matrix: 0.423–0.776 ms per synthetic tool RPC; 786 bytes for
direct response, 884 decline, 882 cancel and 946 accept, measured as JSON-encoded
app-server results. Each mode used four tool calls and three form elicitations.
These responses grant nothing. Handshake/thread/status RPCs are additional
diagnostic calls; the stated 16 count covers tool calls only.

## Verification record

Baseline: `.venv/bin/python -m unittest discover -s tests -q`: **1,101 PASS**.
The first new narrow run exposed an incorrect test expectation: scheduled
execution returns `UNSUPPORTED_CREATION_COMBINATION`, while
`SCHEDULING_UNVERIFIED` is the preview blocker. The assertion was corrected after
inspecting validation; production behavior was unchanged. The corrected narrow
run passed all 14 tests then present; a fifteenth tests the synthetic checker.

The existing `scripts/verify_release.py` workflow passed the Python suite,
all **16 existing synthetic MCP checkers**, Python compilation, dependency and
frozen-environment checks, shell/zsh syntax, setup preflight, all bundled/script
AppleScript compilation, documentation and whitespace, and fresh task-free
launcher/console declaration parity. This is a source/regression check, not a
new release acceptance.

Final post-edit verification:

| Check | Outcome |
| --- | --- |
| Full Python suite | PASS, 1,116 tests, zero skips. |
| Existing synthetic MCP checkers | PASS, all 16. |
| New write-approval checker | PASS, 10 scripted stdio calls. |
| New narrow approval suite | PASS, 15 tests. |
| Actual installed Codex probe | PASS as transport evidence, four modes; human UI acceptance unverified. |
| Python compilation, sh/zsh syntax | PASS. |
| AppleScript compilation | PASS, all 12 source/script files; compiled only. |
| Source inventory and fresh launcher/console declarations | PASS, tranche36.0 / 22 / 60. |
| Documentation and whitespace | PASS, 70 Markdown files checked. |
| Temporary sdist/wheel and clean installation | PASS, all 13 installation checks, empty dependency cache and spaces/Unicode paths. Temporary artifacts removed. |
| Frozen local environment | Initially FAIL after the sdist documentation manifest changed; corrected with `uv sync --frozen --python 3.11.16`, then `uv sync --frozen --check --python 3.11.16` PASS. Dependencies/lockfile unchanged. |

The final aggregate checker output remains `INCOMPLETE` because it recorded the
pre-refresh environment failure. Its other checks passed; the isolated failed
check was rerun successfully after refreshing editable package metadata. This
failure is retained rather than rewriting its evidence or rerunning the full
suite without a source-code change. The separate temporary package tests passed
with fresh metadata as well. No clean-machine/live acceptance is inferred.

Separately passed: new 10-call synthetic checker and four-mode actual installed
Codex app-server probe. Early probe setup attempts failed on a quoted override
key and on counting disabled server inventory as connected. These were corrected
before any fixture tool invocation; they did not establish acceptance evidence.

Fresh registered acceptance, actual human UI acceptance/rejection, live reads,
live creation and independent live verification were **skipped deliberately**.
Persistent registration remained `THINGS_ALLOW_WRITES=false`; no MCP registration
command or configuration write was performed. No Things mutation or Things UI
navigation occurred. No commit, push, pull, reset, clean or release publication
occurred.

## Handoff and next gate

The investigation/fallback changes can be reviewed independently. **Tranche 37's
integrated feature is not source-ready**, and no live write should be proposed
as ready to run. The [future registered and live acceptance plan](tranche-37-acceptance.md)
names one exact synthetic Inbox task but remains blocked on trusted approval,
full source implementation and real human rejection/acceptance evidence. This
document supplies no write approval.
