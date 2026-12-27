# Observation API and Tracing

See [license](../LICENSE).

## Observation API

One instrumentation point produces both metrics and traces (Micrometer Observation).

```java
@Service
class OrderService {
    private final ObservationRegistry registry;
    OrderService(ObservationRegistry registry) { this.registry = registry; }

    Order place(Order o) {
        return Observation.createNotStarted("order.place", registry)
            .lowCardinalityKeyValue("channel", o.channel())      // metric + span tag
            .highCardinalityKeyValue("order.id", o.id())         // span tag only
            .observe(() -> doPlace(o));
    }
}
```

Or annotate with `@Observed(name = "order.place")` and register an `ObservedAspect` bean (needs `spring-boot-starter-aspectj` on Boot 4 / `spring-boot-starter-aop` on Boot 3). Customize via `ObservationFilter`, `ObservationPredicate`, and `ObservationConvention` beans.

## Tracing with OpenTelemetry

- **Boot 3.x**: `io.micrometer:micrometer-tracing-bridge-otel` and `io.opentelemetry:opentelemetry-exporter-otlp` (versions managed by Boot).
- **Boot 4.x**: `org.springframework.boot:spring-boot-starter-opentelemetry` (OTLP traces, metrics, and logs) or `spring-boot-starter-zipkin`. Prefer starters over individual modular artifacts and verify property names against the installed Boot release.

```yaml
management:
  tracing:
    sampling:
      probability: 1.0        # default 0.1; use 1.0 only in dev/test
  # Boot 3.5:
  # otlp:
  #   tracing:
  #     endpoint: http://localhost:4318/v1/traces
  # Boot 4.0:
  opentelemetry:
    tracing:
      export:
        otlp:
          endpoint: http://localhost:4318/v1/traces
spring:
  application:
    name: orders               # becomes service.name
```

- Propagation defaults to W3C `traceparent`; `management.tracing.propagation.type` can add B3.
- Auto-instrumented: Spring MVC/WebFlux and `RestClient`, `RestTemplate`, `WebClient` created from injected builders.
- Messaging and custom transports require explicit opt-in or manual header propagation: for Kafka enable `spring.kafka.template.observation-enabled=true` and `spring.kafka.listener.observation-enabled=true`; for NATS/gRPC verify explicit header/metadata trace context propagation instead of assuming tracing dependencies enable it automatically.
- Never put PII or secrets in span attributes.
