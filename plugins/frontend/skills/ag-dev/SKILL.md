---
name: ag-dev
description: Use before planning or changing AG Grid columns, themes, styling, cell renderers, data or row models. Verify APIs against the installed version.
---

## Identify the installed AG Grid version and framework

Check imports, the project lockfile and installed Grid package metadata in node_modules. Identify the wrapper (React, Angular, Vue or vanilla JavaScript).

## Don't guess

Whenever writing code, you must have a clear source for the APIs you use, whether that's following existing patterns, instructions from the user or consulting our docs. If you're unsure, do research to ground your actions.

## Prefer the purpose-built feature over a general-purpose primitive

Where the product ships a dedicated feature for what you are building, use it — not a `valueGetter`, a custom cell renderer, hand-rolled state or your own event wiring that produces the same visible result. Sorting, filtering, aggregation, export and the UI all understand the built-in feature; a primitive is opaque application code that has to re-implement that behaviour and keep it in step by hand.

"The primitive renders the right value" is not a reason to reject the built-in feature. Neither is the feature being unfamiliar to you: your training data lags the current version, so unfamiliar is not evidence of unsupported.

**Check before you implement, not after.** Before building a requested capability out of a primitive, scan `references/grid/documentation-index.md` for a slug describing that capability and read the page if one plausibly matches. For Enterprise features, follow the module-registration guidance in the product recommendations.

## Offline documentation

Use the product index and local snapshots only. Verify APIs against installed types. Report missing evidence. Never open external links.

## AG Grid recommendations

Read `references/grid/recommendations.md` for module registration, version-specific APIs and common implementation errors.
