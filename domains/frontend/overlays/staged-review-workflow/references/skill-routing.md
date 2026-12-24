# Skill routing

Coordinator only: read after freezing the changed paths/hunks. Workers receive only their selected criteria/resources, not this entire matrix.

Apply the [contract's selection rules](review-contract.md#selection-and-coverage): baseline once, specialists only for a specific changed-hunk risk and no generic substitute for missing criteria. An extension or installed dependency alone is insufficient. All selected checklists remain subordinate to [the finding gate](finding-gate.md).

Use `{{Domain}} Reviewer` for baseline and non-security specialist seats. Use `{{Domain}} Security Reviewer` for the security specialist seats below, with distinct independent packets/angles. Use `{{Domain}} Review Validator` only for semantic validation.

| Diff evidence / question | Skill | Review emphasis |
|---|---|---|
| Type contract, assertion, unsafe narrowing, async error boundary | `typescript-code-reviewer` | Reachable type/runtime failure |
| State ownership, hook ordering, component contract | `frontend-ui-engineering` | Observable state/component behavior |
| Effect, subscription, cleanup, async synchronization | `react-useeffect` | Stale values, races and disposal |
| React and Next.js performance | `vercel-react-best-practices` | Request waterfalls, bundle size, rendering and re-renders using bundled rules |
| TanStack Query / React Query hooks, query-key factories, query functions/options, mutations or QueryClient/cache operations | `frontend-ui-engineering` | Key identity and all query inputs; enabled/dependent queries; invalidation/refetch matching; mutation ordering and awaited completion; optimistic rollback, cancellation and cache consistency; locked-version semantics |
| Changed render cost, bundle or server/client boundary | `performance-optimization` | Evidence of a performance regression |
| Auth, permissions, untrusted data/HTML, secrets, storage, analytics | `secpriv-code-review` | Exploit/privacy path; dispatch {{Domain}} Security Reviewer |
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

For TanStack Query, inspect the pinned callers, key factories, mutation handlers and version-relevant library documentation. A changed wrapper or shared key factory triggers this row even when the changed file has no direct package import. An unchanged installed dependency alone does not. Use matching implementation source for claims about callbacks, invalidation promises, cancellation or cache defaults.

Overlapping Skills are not automatically cumulative. Select both only for distinct evidence-backed questions. Record a covered/deferred reason for overlaps; do not hide a material unreviewed risk to fit a budget. A selected Skill still receives its full mode quorum. Never add excluded specialist workflows. Source alone cannot prove rendered visual quality; use supplied version-relevant visual evidence and disclose limits.
