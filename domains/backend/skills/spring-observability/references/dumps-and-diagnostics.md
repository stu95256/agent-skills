# Heapdump, Threaddump, and Runtime Diagnosis

See [license](../LICENSE).

## Caveats

- `/actuator/heapdump` returns an HPROF file containing everything in memory (credentials, tokens, personal data), pauses the JVM, and can be gigabytes in size.
- `/actuator/threaddump` reveals class names, thread states, and sometimes parameters; treat it as sensitive diagnostic data.
- Never expose either over public HTTP. The only exception is a temporary, explicitly authorized window with admin authentication, TLS, and internal network restriction (separate management port), removed afterward.
- Treat downloaded dumps as sensitive data: store encrypted, delete after analysis, and never attach to public tickets.
- Restrict access explicitly via `management.endpoint.heapdump.access=none` on Boot 3.4+/4 (or `enabled=false` on older 3.x releases).

## Safe configuration

```yaml
management:
  endpoints:
    web:
      exposure:
        include: health,info,threaddump     # heapdump only when explicitly authorized
  endpoint:
    threaddump:
      access: read-only
```

Pair with a Spring Security chain restricting `EndpointRequest.to("heapdump", "threaddump")` to an admin role on an internal management interface.

## Going deeper

Actuator metrics (`jvm.memory.used`, `jvm.gc.pause`, connection pools, `executor.*`) help narrow issues before reaching for JDK diagnostics (`jcmd`, `jstack`, `jfr`, `jmap`).
