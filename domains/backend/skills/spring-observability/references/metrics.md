# Micrometer Metrics

Boot auto-configures a composite `MeterRegistry` plus a registry for each `micrometer-registry-*` found on the classpath. See [license](../LICENSE).

## Export

- Prometheus scrape: add `io.micrometer:micrometer-registry-prometheus` (version managed by Boot) and expose `prometheus`. Endpoint: `/actuator/prometheus`.
- OTLP push: `io.micrometer:micrometer-registry-otlp`, then `management.otlp.metrics.export.url=http://collector:4318/v1/metrics`. With Boot 4, `spring-boot-starter-opentelemetry` also provides OTLP export of metrics, traces, and logs—verify exact property names against the installed Boot version.
- Disable all exporters in tests: `management.defaults.metrics.export.enabled=false`.

## Common tags

```java
@Bean
MeterRegistryCustomizer<MeterRegistry> commonTags(@Value("${spring.application.name}") String app) {
    return r -> r.config().commonTags("application", app);
}
```

Package note: Boot 3.x uses `org.springframework.boot.actuate.autoconfigure.metrics.MeterRegistryCustomizer`; Boot 4.x uses `org.springframework.boot.micrometer.metrics.autoconfigure.MeterRegistryCustomizer`. Alternatively set `management.metrics.tags.application=${spring.application.name}`.

## Custom metrics

```java
Counter.builder("orders.created").tag("channel", "web").register(registry).increment();
Timer.builder("orders.processing").publishPercentileHistogram().register(registry).record(() -> process());
Gauge.builder("orders.queue.size", queue, Queue::size).register(registry);
```

- Use `@Timed`/`@Counted` only with `TimedAspect`/`CountedAspect` beans and AspectJ present.
- Keep tag cardinality bounded (never user IDs, raw URLs with IDs, or exception messages).
- HTTP server metrics (`http.server.requests`) are enabled by default; enable histograms with `management.metrics.distribution.percentiles-histogram.http.server.requests=true`.
- JVM, connection pool, cache, messaging, and executor metrics are auto-registered when the corresponding starters are present.

## Testing

Use `SimpleMeterRegistry` in unit tests, and `@AutoConfigureObservability` (or enable export explicitly) in test slices that disable metrics by default.
