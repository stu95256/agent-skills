---
name: flamingock
description: Configure, implement, or review Flamingock Java and Spring Boot migrations, including MongoDB Spring Data target systems and changes.
---

# Flamingock migrations

Inspect the installed Flamingock version, edition, build, target system, audit store and existing change history before suggesting code. Consult documentation and the official skill matching that version; their APIs and supported target systems may change. Preserve already deployed change identities and ordering.

- Distinguish initial setup, target-system configuration and individual changes. Reuse the established Spring or standalone integration and do not silently switch edition or database integration.
- For MongoDB Spring Data, inspect the registered target system and `MongoTemplate`. The official Spring Data change guidance separates DDL from DML and treats DDL as non-transactional; confirm the installed release's rules before implementing.
- Plan safe retries, idempotency, rollback or compensation, concurrency and partial failure against the actual target system. Never assume a migration is transactional without verifying the driver, database topology and Flamingock configuration.
- Verify change discovery, ordering, permissions and behavior with isolated test data; do not run migrations on a live database merely as a verification step.
- For Mongock transitions, inspect existing audit history and the official migration guide before choosing compatibility handling; do not rewrite previously applied changes.

Sources: [Flamingock documentation](https://docs.flamingock.io/), [official Flamingock skills](https://github.com/flamingock/flamingock-skills/tree/67d83e68814443ef049d8c43679f82cdd5822288).
