---
name: idempotency-patterns
description: Implement or review idempotent HTTP commands, gRPC mutations, and message consumers (including NATS JetStream) in Spring Boot 4 using storage-backed idempotency keys, payload conflict checks, and safe concurrency handling.
---

# Idempotency Patterns

Use database-backed uniqueness and atomic claims to make retried commands and at-least-once message consumers safe against duplicate side effects. Do not rely on in-memory maps or ephemeral caches as the sole business idempotency guard.

## Define the idempotency contract

- Scope every key by authenticated **tenant/principal + operation + client idempotency key**; a raw client key must never let one tenant read or replay another tenant's response.
- Authenticate and authorize before both initial execution and replay.
- Store a canonical request payload hash, status/state (`IN_PROGRESS` / `COMPLETED`), replayable response body and allowlisted headers (never cookies, bearer tokens, or hop-by-hop headers), and bounded key/response sizes.
- Define explicit contract responses for **same key + different payload** (e.g. `409 Conflict` / `422`) and **concurrent in-progress duplicate** (retryable conflict or bounded wait).

## Storage-backed atomic claim (MongoDB and SQL)

Never use a racy check-then-insert (`exists` then `insert`). Enforce uniqueness at the datastore:

- **MongoDB**: back the idempotency collection with a unique compound index on `(tenant/principal, operation, key)`. Claim the key via an atomic insert (handling `DuplicateKeyException`) or conditional upsert, and when multi-document atomicity with the business write is required, confirm replica-set topology and use the same `MongoTransactionManager` / session. When the key already exists, load the stored record, compare the canonical payload hash, and replay the stored result only if the hash matches.
- **SQL (PostgreSQL / relational)**: use a composite primary/unique key and atomic claim (`INSERT ... ON CONFLICT DO NOTHING RETURNING`) inside the same transaction and database as the business write. Roll back the claim if the business write fails; under snapshot/serializable isolation, retry the entire transaction rather than catching a unique violation inside an aborted transaction.
- Replay the **stored result** rather than reconstructing it from mutable current entity state.

## External effects and message consumers

- A database transaction cannot atomically span an external HTTP/gRPC payment or email call. Persist an outbox record with the business write and let a retryable worker invoke the external provider with a stable provider idempotency key; reconcile uncertain outcomes after timeouts before retrying irreversible actions.
- For message consumers (such as NATS JetStream or Kafka), record a unique `(consumer, messageId/eventId)` marker atomically with the state projection (or use a naturally idempotent state transition) and acknowledge (`ack`) only after the write commits.
- Align key retention/TTL with the real client retry or broker redelivery window. Document that deleting expired keys allows later repeats to run again—TTL is not an eternal exactly-once guarantee.

## Verification and gotchas

- Test simultaneous identical requests, same-key conflicting payloads, tenant isolation, rollback after claim, response replay after connection loss, and crash-recovery retries against a real containerized database (not an in-memory mock).
- Common mistakes: check-then-act races, using a JVM map or Redis TTL alone for financial/business writes, replaying across tenants, blindly retrying timed-out external writes, or expiring keys shorter than the client/broker retry window.

Adapted from [rrezartprebreza/spring-boot-skills `idempotency-patterns`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/idempotency-patterns) ([MIT](LICENSE)). See [Spring transaction management](https://docs.spring.io/spring-framework/reference/data-access/transaction.html) and [MongoDB unique indexes](https://www.mongodb.com/docs/manual/core/index-unique/).
