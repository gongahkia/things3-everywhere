# v0.1.0 license scope and dependency review

The owner selected the [MIT License](https://opensource.org/license/mit) on
2026-11-19 for project-owned source, tests, scripts and documentation. The
historical license text is preserved in Git. Package metadata retains the
`MIT` expression. The current local checkout omits the license file by owner
choice.

## Authority and provenance

All 51 commits at baseline `b7567c0efbebcc9af1679adeb13eb9376c0219dd` have
one of two Gabriel Ong author identities. The owner confirmed that both identities
are theirs. The full name Gabriel Ong Zhe Mian and year 2026 are grounded in that
history; the copyright notice uses those values. Authority rests on the owner's
explicit licensing decision and confirmation, not on an assertion that Git
authorship independently proves legal title.

The preserved [upstream review](upstream-review.md) records an original Python
adapter and fixed AppleScripts, without adopting either investigated upstream
implementation. The inspected release payload has no vendored dependency source,
third-party asset collection, Things executable or scripting dictionary. The six
bundled AppleScripts are tracked project integration resources. No conflicting
third-party copyright notice or separate contributor was identified in the
reviewed project payload/history. Dependency code is not relicensed as project
code; upstream and historical review documents retain their original statements.

## Dependencies and redistribution

The earlier macOS review covered MCP 1.28.0, AnyIO 4.15.1 and JSON Schema
4.26.0. The current lockfile pins MCP 1.30.0, AnyIO 4.16.0 and JSON Schema
4.26.0. Their installed Linux distribution metadata lists MIT for all three.
Build-only Hatchling 1.32.4 declares MIT. The table below records the earlier
Mac review. Recheck the installed Mac distributions before redistribution.

| Dependency group | Terms observed |
| --- | --- |
| MCP, AnyIO, JSON Schema, Pydantic and several other transitives | MIT; retain applicable copyright and permission notices when redistributing copies. |
| HTTPX, HTTPCore, Starlette, Click, Uvicorn and others | BSD; retain applicable notices/disclaimers and respect non-endorsement terms. |
| Python Multipart | Apache-2.0; retain the license and applicable notices, mark modified files and preserve any applicable upstream NOTICE attribution. |
| Cryptography | Apache-2.0 OR BSD-3-Clause; keep the terms applicable to the redistributed components. |
| Certifi's CA certificate bundle | MPL-2.0; preserve its Mozilla provenance/license notice and comply with covered-source availability when redistributing covered material. |
| Typing Extensions | PSF-2.0 with the accompanying historical license notices. |
| CFFI | MIT-0 at package level; separately bundled native components may have their own terms. |

The current project wheel/sdist declare dependencies rather than vendoring them.
No term identified in this review requires changing the license of the separate
project-owned files from MIT. Dependency licenses remain independent; a project
MIT file does not satisfy every dependency's redistribution requirements.

If distributing a virtual environment, frozen application or dependency bundle,
preserve the applicable upstream license/notice files and review included native
components. MPL-covered files and modifications retain their own obligations;
unrelated files in a larger work need not become MPL. See the
[MPL text](https://www.mozilla.org/en-US/MPL/2.0/) and
[Mozilla guidance](https://www.mozilla.org/en-US/MPL/2.0/FAQ/).

This is an installed-package/license-file review for the tested macOS environment,
not an independent legal-title audit of every native transitive component.
Windows-only PyWin32 was not installed or audited and is not the release target.
No new dependency was vendored and no third-party source or notice was changed.
