---
name: nats-jetstream
description: Design, implement, troubleshoot, or review Java and Spring Boot applications using NATS and NATS JetStream (jnats), including streams, subjects, pull/push consumers, acknowledgements, redelivery, and lifecycle management.
---

# NATS and JetStream (Java / Spring)

Inspect the installed `io.nats:jnats` version, NATS server version/capabilities, Spring integration pattern, existing stream/consumer provisioning, and deployment topology first. Do not upgrade client libraries or assume server features without checking the target environment.

## Connection and lifecycle

- Configure `Options` explicitly with connection/reconnect timeouts, reconnect limits, error/connection listeners, and TLS/auth matching the environment; never embed credentials or NKeys in source or logs.
- Drain and close `Connection` and active `Dispatcher`/consumers cleanly on Spring shutdown (`@PreDestroy` or `SmartLifecycle`) so in-flight messages finish or return cleanly rather than stalling or dropping.
- Keep blocking `fetch` or polling loops off request/event threads and bound worker concurrency explicitly.

## Streams, subjects, and consumers

- Treat subject hierarchies (`domain.entity.event`) as versioned contracts; check wildcard overlap (`*`, `>`) across streams because JetStream rejects or misroutes overlapping stream subjects.
- Verify whether streams and durable consumers are provisioned by infrastructure (IaC/CLI/migrations) or application startup. Ensure startup provisioning is idempotent and does not silently alter retention, storage (`File` vs `Memory`), replicas, or discard policy on existing streams.
- Prefer **pull consumers** for worker queues and scalable processing so consumers control backpressure and batch size; use push or ordered consumers only when the delivery model requires them.
- Configure `ackWait`, `maxDeliver`, backoff, `maxAckPending`, and deduplication windows (`Nats-Msg-Id`) deliberately against real processing latency and payload size limits.

## Delivery semantics, acknowledgements, and errors

- Design handlers for **at-least-once** delivery unless end-to-end deduplication is proven. Pair state writes with idempotent processing rather than assuming JetStream prevents duplicate side effects.
- Explicitly settle every message on all code paths: `ack()` only after durable processing succeeds, `nak()` or `nakWithDelay()` for transient failures, `term()` for poison/invalid messages (with diagnostic routing or dead-letter handling), and `inProgress()` for legitimately long work before `ackWait` expires.
- Distinguish `JetStreamApiException`, `IOException`, and `InterruptedException`; never swallow exceptions or acknowledge a message whose business write failed or rolled back.

## Verification

- Test stream/consumer wiring, subject routing, redelivery, `nak`/`term`, duplicate `Nats-Msg-Id`, and shutdown drain against a pinned NATS server container (`--js` enabled) via Testcontainers rather than mocks alone.

Sources: [NATS JetStream documentation](https://docs.nats.io/nats-concepts/jetstream), [jnats Java client](https://github.com/nats-io/nats.java), [NATS server releases](https://docs.nats.io/release-notes).
