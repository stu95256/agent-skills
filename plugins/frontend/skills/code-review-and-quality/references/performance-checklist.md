# Performance Review Checklist

- Compare how often the work ran before and after the change. Follow loops and fan-out through remote calls, queries, serialization, disk I/O, and rendering where applicable.
- Trace the critical path: extra serial work, blocking I/O, contention, unbounded concurrency or buffering, and retained state can affect different resources and callers.
- Check cache identity, invalidation, lifetime, and memory growth. Account for batching, pagination, bounds, or reuse that may disprove a suspected regression.
- Tie the finding to a supported workload and a meaningful cost. Use matching measurements when available; a demonstrable change in work or resource bounds also counts. Do not invent latency, traffic, or data-volume figures.
