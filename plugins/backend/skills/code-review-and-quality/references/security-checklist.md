# Security Review Checklist

- Trace changed paths from untrusted sources to sensitive operations or outputs. Account for input handling, validation, encoding, and any upstream guards before concluding that a boundary is breached.
- Check authentication and authorization separately. Verify privilege, resource ownership, and tenant boundaries where access is actually enforced, not only in callers or UI controls.
- Trace secrets and sensitive data through responses, errors, logs, telemetry, caches, and persistence. Verify who can read the data and where changes broaden exposure or retention.
- For dependency or build changes, check the resolved dependency, integrity settings, and which code executes with privileged access. Do not infer an affected path from a package or API name alone.
