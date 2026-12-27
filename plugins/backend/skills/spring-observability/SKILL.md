---
name: spring-observability
description: Implement or review observability in Spring Boot 3/4 applications, covering Actuator endpoint exposure and health probes, Micrometer metrics, Observation API, OpenTelemetry tracing, structured logging with correlation IDs, and safe dump handling.
---

# Spring Boot Observability

Covers Actuator, Micrometer, the Observation API, OpenTelemetry tracing, and structured logging. Inspect the project's effective Spring Boot version (3.x vs 4.x) and installed observability starters (`spring-boot-starter-actuator`, `micrometer-registry-*`, `spring-boot-starter-opentelemetry`, logging configuration) first. Pin dependency versions through the Boot BOM and do not add explicit versions for Boot-managed artifacts.

## Safety rules

- Never read or print secrets (`.env`, credentials, tokens) while inspecting configuration or `/actuator/env`.
- Never expose `heapdump` or `threaddump` over public HTTP; only allow a temporary, explicitly authorized window with admin authentication, TLS, and internal network restriction, then remove it.
- Never expose `env`, `configprops`, `loggers`, or `shutdown` in production without authentication and network restrictions. Use an explicit allow-list for `management.endpoints.web.exposure.include` (never `"*"`).

## Topics

Read only the reference relevant to the change:

- [Actuator, health groups and probes, endpoint exposure](references/actuator.md)
- [Micrometer metrics and Prometheus/OTLP export](references/metrics.md)
- [Observation API and tracing with OpenTelemetry](references/tracing-observation.md)
- [Structured logging and correlation IDs](references/logging.md)
- [Heapdump, threaddump, and runtime diagnosis caveats](references/dumps-and-diagnostics.md)

## Review and verification checklist

- Only required Actuator endpoints are exposed and secured (separate management port where supported).
- Liveness probes exclude external dependencies; readiness includes only critical dependencies.
- Metric tags remain low-cardinality (never user IDs, raw URLs with IDs, or exception messages); common tags (`application`, `env`) are consistent.
- Tracing sampling probability is deliberate (Boot default `0.1`), and messaging/gRPC trace context propagation is explicitly verified rather than assumed.
- Production logs use structured JSON with `traceId`/`spanId` or correlation IDs and contain no secrets or raw PII.
- Custom observations/metrics and health indicators have focused tests (`SimpleMeterRegistry`, `@AutoConfigureObservability`).

Adapted from [Awesome Copilot's Spring Boot Observability](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/spring-observability) ([MIT](LICENSE)). See [Spring Boot observability](https://docs.spring.io/spring-boot/reference/actuator/observability.html) and [Micrometer reference](https://docs.micrometer.io/micrometer/reference/).
