---
name: javers-audit
description: Configure, implement, or review JaVers Java object auditing and diffing in Spring Boot applications, including MongoDB or SQL snapshot repositories, domain modeling, sensitive field exclusion, and audit queries.
---

# JaVers Object Auditing

Inspect the installed JaVers version, Spring Boot and Spring Data versions, persistence backend (`javers-spring-boot-starter-mongo` vs `javers-spring-boot-starter-sql`), existing `jv_snapshots` / audit collections or tables, and domain mappings first. Verify Spring Boot 4 and Jakarta/Jackson compatibility against the actual installed JaVers release before changing starters or configuration.

## Domain modeling and diff boundaries

- Classify types intentionally (`@Entity`, `@ValueObject`, `@Value`, or custom comparators). Wrong classification causes unstable IDs, missing diffs, or oversized snapshot graphs.
- Use `@DiffIgnore` on secrets, tokens, passwords, derived/transient state, and noisy technical fields so sensitive data is never persisted into audit history.
- Use `@ShallowReference` on large aggregates or cross-aggregate references to avoid recursive graph traversal, unbounded snapshot bloat, and unintended lazy loading.
- Preserve existing `@TypeName` and property names when refactoring audited classes; renaming classes or fields without `@TypeName` or a migration plan breaks historical snapshot lookup and diff reconstruction.

## Spring integration, identity, and consistency

- Check how auditing is triggered (`@JaversSpringDataAuditable` on repositories, `@JaversAuditable` AOP aspects, or explicit `javers.commit(...)`). Proxy-based annotations are bypassed by self-invocation and bulk/template operations (`MongoTemplate`, native queries) that do not go through the audited repository method.
- Configure `AuthorProvider` explicitly from the verified security context with a safe fallback for system/background jobs; never trust unverified request parameters as the audit author.
- Verify transaction and failure semantics on the actual datastore: on MongoDB without multi-document transactions (or separate commit calls), business writes and JaVers commits can diverge on failure or retry. Do not assume an audit commit rolls back automatically unless both share an active transaction/session.

## Storage, performance, and verification

- Treat JaVers snapshot collections/tables (`jv_snapshots`, `jv_head_id`, SQL tables) as growing production data: verify indexes match actual `QueryBuilder` access patterns (by instance ID, class, author, commit date) and plan retention/archiving where required.
- Test creation, update, delete, `@DiffIgnore` exclusion, `@ShallowReference` boundaries, author attribution, and JQL (`findSnapshots`, `findChanges`) against a representative database container.

Sources: [JaVers documentation](https://javers.org/documentation/), [JaVers Spring Boot integration](https://javers.org/documentation/spring-boot-integration/), [JaVers repository](https://github.com/javers/javers).
