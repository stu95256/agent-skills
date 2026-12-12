---
name: spring-data-mongodb
description: Implement, debug, or review Spring Data MongoDB documents, repositories, MongoTemplate queries, indexing, and transactions.
---

# Spring Data MongoDB

Inspect the Boot and Spring Data versions, synchronous versus reactive stack, configured MongoDB topology, mapping conventions and existing migrations. Resolve property names and APIs from the installed version, not examples for a different Boot major.

- Choose document embedding and references according to access patterns, bounded growth and consistency requirements. Preserve stored field names, identifier types, conversions and compatibility with existing documents.
- Follow existing repository or template patterns; verify query filters, projections, sort and pagination against the actual data and indexes. Manage index creation through the project's established process rather than assuming annotations create indexes automatically.
- For concurrent updates, examine atomic operators, optimistic versioning and write-result handling. Multi-document transactions need appropriate topology, transaction manager and session propagation; do not assume `@Transactional` alone enables them.
- Keep reactive work non-blocking and use the corresponding reactive infrastructure; do not mix imperative and reactive transaction contexts implicitly.
- Exercise mapping, queries and changed index or transaction semantics against a representative MongoDB test deployment, including failure or concurrency cases where relevant.

Sources: [Spring Data MongoDB reference](https://docs.spring.io/spring-data/mongodb/reference/), [MongoDB transactions](https://www.mongodb.com/docs/manual/core/transactions/).
