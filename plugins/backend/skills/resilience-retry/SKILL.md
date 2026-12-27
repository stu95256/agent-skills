---
name: resilience-retry
description: Implement or review retries, backoff, and concurrency limits in Spring Boot 4 / Spring Framework 7 using core @EnableResilientMethods, @Retryable, and @ConcurrencyLimit, including proxy/transaction boundaries and deadline budgets.
---

# Core Resilience (Boot 4 / Framework 7)

Spring Framework 7 provides built-in declarative retry and concurrency limiting under `org.springframework.resilience.annotation`. This is **not** a repackaging of the separate `spring-retry` project; package names, attributes, and exhaustion behavior differ. Inspect the project's actual Boot/Framework version and existing resilience libraries (Resilience4j, `spring-retry`, or Framework 7 core) before introducing a new mechanism.

## Enable and configure core resilient methods

Enable core resilience once with `@EnableResilientMethods` on a `@Configuration` class, then apply `@Retryable` for transient failures and `@ConcurrencyLimit` as a lightweight bulkhead:

```java
@Configuration
@EnableResilientMethods
class ResilienceConfig { }

@Service
class CatalogClient {
    @Retryable(
        includes = ConnectException.class,
        maxRetries = 4,
        delay = 200,
        multiplier = 2.0,
        maxDelay = 2000,
        jitter = 50)
    CatalogItem find(UUID id) { ... } // idempotent read
}

@ConcurrencyLimit(4)
Report generateReport(UUID id) { ... }
```

- `maxRetries` counts retries **after** the initial call (`maxRetries = 4` means 5 total attempts).
- Backoff attributes (`delay`, `multiplier`, `maxDelay`, `jitter`) are flat on `@Retryable` (no nested `@Backoff`); `multiplier = 1.0` means fixed delay.
- Core resilience has **no `@Recover`**: when retries are exhausted, the last exception propagates to the caller—handle or translate it at the orchestration boundary.
- Advice is proxy-based: self-invocation bypasses `@Retryable` and `@ConcurrencyLimit`. Place retry **outside** a `@Transactional` bean when each attempt needs a fresh transaction rather than retrying inside a rollback-only transaction.

## Failure classification and deadline budgets

- Classify exceptions at the transport boundary (HTTP/gRPC/NATS clients may wrap connect or timeout exceptions). Retry only explicitly approved transient exceptions, never arbitrary `Exception`.
- Treat a write timeout as an **unknown outcome**. Retry mutating commands only with provider-supported idempotency using the exact same idempotency key and payload; reconcile uncertain outcomes rather than fabricating success.
- Budget all attempts, backoff delays, connection-pool waits, and downstream latency inside the caller's overall deadline. Per-attempt timeouts are not a total deadline, and a retry wrapper does not cancel an already-running blocking call.
- Preserve interruption/cancellation and avoid stacking uncoordinated retry layers across gateway, HTTP/gRPC client, and service boundaries.
- Treat auth (`401`/`403`) and validation (`400`/`422`) errors as permanent; handle `409` per API contract and bound any `Retry-After` honoring within the caller's deadline.

## Verification and gotchas

- Test transient recovery, retry exhaustion, non-retryable permanent failures, and interruption **through the real Spring proxy** (not a direct `new Service()` call).
- Common mistakes: importing `org.springframework.retry.annotation` instead of `org.springframework.resilience.annotation`, writing `maxAttempts` instead of `maxRetries`, adding `@Recover` or `@Backoff`, forgetting `@EnableResilientMethods`, retrying self-invoked methods, or retrying inside a rollback-only transaction.

Adapted from [rrezartprebreza/spring-boot-skills `resilience-retry`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/resilience-retry) ([MIT](LICENSE)). See [Spring Framework core resilience reference](https://docs.spring.io/spring-framework/reference/core/resilience.html).
