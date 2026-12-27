# Actuator

Dependency: `spring-boot-starter-actuator`. See [license](../LICENSE).

## Exposure

- Web exposure defaults to `health` only (Boot 3/4). Allow-list explicitly: `management.endpoints.web.exposure.include=health,info,metrics,prometheus`.
- Disable the rest: `management.endpoints.access.default=none` then enable chosen ones (`management.endpoint.<id>.access=read-only`) on Boot 3.4+; older `management.endpoint.<id>.enabled` still works on 3.3 and earlier.
- Move to an internal port where supported: `management.server.port=9090` (and `management.server.address`).
- Protect sensitive Actuator endpoints with Spring Security (`EndpointRequest`) and network restrictions.
- Info: `management.info.env.enabled=true`, `management.info.git.mode=simple`, `management.info.build` via the build plugin's `build-info` goal.

## Health

```yaml
management:
  endpoint:
    health:
      show-details: when-authorized
      roles: ACTUATOR_ADMIN
      probes:
        enabled: true
      group:
        readiness:
          include: readinessState,db
        liveness:
          include: livenessState
```

- Probes (`/actuator/health/liveness`, `/readiness`) are enabled automatically on Kubernetes; enabling them elsewhere requires `probes.enabled=true` (Boot 4 enables them by default).
- Liveness must not depend on external systems (a failing database or broker must not restart the pod). Put external dependencies only in readiness when appropriate.
- Custom indicators: implement `HealthIndicator` (or `ReactiveHealthIndicator`); keep checks fast with explicit timeouts.
- Graceful shutdown: `server.shutdown=graceful` and `spring.lifecycle.timeout-per-shutdown-phase=30s`.

## Other useful endpoints

`metrics`, `prometheus`, `loggers` (changes levels at runtime; protect), `httpexchanges` (needs an `HttpExchangeRepository` bean), `scheduledtasks`, `caches`, `startup` (needs `BufferingApplicationStartup`). Treat `env`, `configprops`, `beans`, and `mappings` as sensitive.
