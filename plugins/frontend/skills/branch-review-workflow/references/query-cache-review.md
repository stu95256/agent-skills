# Query and cache identity

Trace the changed key, wrapper or mutation through a pinned caller to the actual read/write. For application-owned caches such as a local Map, use the implementation directly. Apply TanStack Query semantics only when that library is on the path.

- **Identity:** vary one result-changing input (tenant, record, filter, page or locale) while the same client survives. Do the calls now share data? Check upstream scoping, canonicalization, explicit resets and client lifetime before reporting.
- **Reads:** trace dependent inputs across disabled → enabled, record switches and concurrent requests. Distinguish intentional previous data from stale data committed to the wrong record.
- **Writes:** compare invalidation filters with real list/detail keys and the caller's completion contract. Check a failed optimistic write interleaved with a successful one. Can cancellation, rollback or a late response discard newer state?

Use the affected importer's locked implementation for library-specific timing, matching and defaults. Missing decisive source leaves a gap. Require a reachable incorrect result. An unused dependency or a differently spelled key alone establishes nothing.
