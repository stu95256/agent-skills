# Structured Logging and Correlation IDs

See [license](../LICENSE).

## Structured logging (Boot 3.4+ / Boot 4)

Built in with no extra dependency for ECS, Logstash, and GELF formats.

```yaml
logging:
  structured:
    format:
      console: ecs        # also: logstash, gelf
      file: ecs
    ecs:
      service:
        name: orders
        version: 1.4.0
        environment: prod
```

- Customize JSON with `logging.structured.json.include/exclude/rename/add.*`. For code-based customization, implement `StructuredLoggingJsonMembersCustomizer` and register it via `logging.structured.json.customizer` or `META-INF/spring.factories` (a Spring `@Bean` alone is not discovered because logging initializes before the application context).
- Custom format: implement `StructuredLogFormatter<E>` and set `logging.structured.format.console` to its class name.
- Use plain text locally and JSON in production profiles (`application-prod.yml`).
- Control stack-trace shaping via `logging.structured.json.stacktrace.*`.

## Correlation IDs

- With tracing on the classpath, `traceId` and `spanId` populate MDC automatically and appear in default and structured logs.
- Without tracing, set a correlation ID in a filter/interceptor and always clear MDC in `finally`.
- Customize the pattern with `logging.pattern.correlation=[%X{traceId:-},%X{spanId:-}] ` and `logging.include-application-name` / `logging.include-application-group`.
- Propagate correlation/trace headers to downstream HTTP, gRPC, and messaging calls.

## Practices

- Never log secrets, tokens, passwords, or raw personal data.
- Change log levels at runtime only via a secured `loggers` endpoint.
