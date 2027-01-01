# Skill routing

For shared API and component changes, include relevant callers in authorized frozen context when available. Read `reviewFocus.impact.pinnedImports` as separate base and new graphs of [dependency, consumer] pairs. The graph follows unambiguous relative imports only, up to 24 edges per side. Check actual symbol use and fallback handling. Record gaps for aliases, dynamic calls or truncation. Context files alone cannot be finding targets.

Coordinator only: read after freezing the changed paths/hunks. Workers receive only their selected criteria/resources, not this entire matrix.

Apply the [contract's selection rules](review-contract.md#selection-and-coverage): baseline once, specialists only for a specific changed-hunk risk and no generic substitute for missing criteria. An extension or installed dependency alone is insufficient. All selected checklists remain subordinate to [the finding gate](finding-gate.md).

Python assigns the installed roles `{{Domain}} Reviewer`, `{{Domain}} Security Reviewer` and `{{Domain}} Review Validator`.

| Diff evidence / question | Skill | Review emphasis |
|---|---|---|
| Changed OpenAPI schema, client declarations or generator settings | [openapi-typescript](../../openapi-typescript/SKILL.md) | Compare canonical schema, generated shape and actual consumer. Trace nullable vs absent, enums and operation IDs. Check locked generator options without regenerating. |
| Type contract, assertion, unsafe narrowing, async error boundary | `typescript-code-reviewer` | Trace the changed type to reachable runtime inputs. Skip when the only question is already handled by the API contract row. |
| State ownership, hook ordering, component contract | `frontend-ui-engineering` | Observable state/component behavior |
| Effect, subscription, cleanup, async synchronization | `react-useeffect` | Stale values, races and disposal |
| React/Next.js rendering, request waterfalls or bundle changes | `vercel-react-best-practices` | Request waterfalls, bundle size, rendering and re-renders using bundled rules |
| Changed result-cache key factories (including local `Map` caches), TanStack Query hooks, options, mutations or QueryClient operations | [query-cache-review](query-cache-review.md) | Trace query identity, invalidation, mutation ordering and rollback across callers. |
| Distinct non-React algorithmic cost or I/O bottleneck beyond the preceding React rules | `performance-optimization` | Evidence of a performance regression |
| Auth, permissions, untrusted data/HTML, secrets, storage, analytics | `secpriv-code-review` | Trace exploit and privacy risks. Mark high risk. |
| Surface hierarchy, dashboard density, new layout or explicit design critique | `frontend-design` | Choose Persuade/Operate/Read/Experience; preserve approved tokens, content and identity |
| Changed UI affordance, copy, responsive or interaction behavior | `web-design-guidelines` | Concrete behavior against applicable project conventions |
| Tailwind tokens, variants or theme scales | `design-system-patterns` | Load only its Tailwind v4 reference for token and utility composition |
| Actual shadcn registry/components/config | `design-system-patterns` | Installed version, component API and theme contract |
| antd components, Form/Table/Modal, tokens | `ant-design` | Installed version and component behavior |
| Grid row identity, columns, renderers or row models | `ag-dev` | Grid API, types and rendering behavior |
| RHF/Zod subscriptions, values, defaults, reset or submission | `react-hook-form-zod` | Input/output types; empty numeric values; dirty refresh; save/Cancel baseline; record identity; awaited submission |
| Translation keys, locale resources, interpolation or i18n config | `internationalization-i18n` | Existing framework/message format; namespaces; plural/interpolation integrity; runtime init; client/server boundary |
| Route loader/action/navigation or routing configuration | `react-router` | Determine version and mode from pinned package/config evidence |
| Changed meaningful behavior tests or explicit TDD-quality review | `test-driven-development` | Public interface, independently derived expectations and realistic failure; no test-count/coverage advice |
| Changed Vitest config, fixtures or mocks | `vitest` | Actual test semantics and framework version |

Read conditional resources only for the selected risk: RHF's form-lifecycle reference, i18n's localization/message-format references, design's surface modes/quality, or TDD's tests/mocking guidance. Do not launch their implementation steps during review. i18next-cli is relevant only to an i18next project and its compatible installed version; no forced framework migration or new CLI dependency. Extraction/status is not proof of translation quality.

For a changed cache key or Query wrapper, even without a library import, inject only the linked query criteria under `skill_used=query-cache-review` and bind its exact path. Do not add the UI skill unless a separate component/state contract changed. Prefer one assignment across related hunks with the same risk and criteria.

Overlapping Skills are not automatically cumulative. Select both only for distinct evidence-backed questions. Record a covered/deferred reason for overlaps; do not hide a material unreviewed risk to fit a budget. A selected Skill still receives its full mode quorum. Never add excluded specialist workflows. Source alone cannot prove rendered visual quality; use supplied version-relevant visual evidence and disclose limits.
