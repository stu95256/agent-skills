---
name: security-audit-logging
description: Design, implement, or review Spring Boot 4 / Spring Security 7 security audit event logging, covering typed event schemas, redaction, post-commit or outbox durability, failure policies, and access controls.
---

# Security Audit Logging

Target the project's installed Spring Boot, Spring Framework, and Spring Security versions; verify Actuator audit APIs before wiring listeners. Use this skill for security and compliance action logs (authentication, authorization denials, privilege changes, sensitive exports, administrative actions)—not for general debug logs/metrics (use `spring-observability`) or entity state diffing (use `javers-audit`).

## Event contract and redaction

- Separate `ATTEMPTED`, `DENIED`, `SUCCESS`, and `FAILED` outcomes explicitly. Never emit a committed `SUCCESS` event before the authoritative business transaction commits.
- Prefer bounded, typed fields: `eventId`, UTC timestamp, verified `actorId`, `tenantId` (only in multi-tenant systems—do not invent tenants), `action`, `targetId`, `outcome`, and a server-generated `correlationId`.
- Unauthenticated events may have no verified actor; never mislabel an untrusted caller-supplied username or header as verified identity, and never accept arbitrary caller text as a correlation ID.
- Serialize events with a structured serializer rather than string concatenation or line interpolation.
- Keep credentials, cookies, bearer tokens, passwords, session secrets, raw request headers/bodies, sensitive documents, and full configurations out of audit records. Sanitize control characters and bound any approved free-text fields; hashing arbitrary identifiers is not automatic anonymization.

## Durability, failure policy, and access separation

- Spring Boot's in-memory `AuditEventRepository` is for development only, not durable audit storage. Authentication events alone do not capture business-level authorization decisions.
- For committed mutations requiring durable audit, pair the business write with an atomic outbox or durable audit store and deliver idempotently by `eventId`; an after-commit listener can still lose events if the process crashes right after commit.
- Choose failure behavior explicitly per operation: a mandatory audit write for a privileged mutation may need to fail the operation, while optional read-audit loss may buffer and alert. Never silently drop mandatory audit events or blindly fail unrelated endpoints.
- Separate application write permissions from investigator read and retention/deletion permissions. Do not expose Actuator `auditevents`, `env`, or `configprops` publicly to inspect audit records.

## Verification and review rules

- Test missing/invalid fields, oversized correlation IDs, redaction of secrets, rollback behavior (ensuring rolled-back writes emit no committed `SUCCESS` event), outbox deduplication, and sink failure behavior.
- In staged/branch review, follow the enclosing workflow's finding gate: report evidenced gaps in redaction, post-commit guarantees, durability, or access controls rather than claiming compliance from log statements alone.

Adapted from [rrezartprebreza/spring-boot-skills `security-audit-logging`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/security-audit-logging) ([MIT](LICENSE)). See [Spring Boot auditing](https://docs.spring.io/spring-boot/reference/actuator/auditing.html), [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html), and [Spring transaction-bound events](https://docs.spring.io/spring-framework/reference/data-access/transaction/event.html).
