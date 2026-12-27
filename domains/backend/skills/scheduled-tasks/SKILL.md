---
name: scheduled-tasks
description: Implement or review Spring Boot 4 / Framework 7 @Scheduled jobs and ShedLock distributed locks, covering cron/time-zone configuration, overlapping execution, multi-instance lock providers (MongoDB/JDBC/Redis), lease expiry, and testing.
---

# Scheduled Tasks and ShedLock

Use Spring Framework 7 scheduling APIs and the project's Boot BOM; preserve installed ShedLock and Spring versions. For reactive scheduled methods, create deferred repeatable work rather than a precomputed result. Virtual-thread scheduling requires explicit Boot configuration and still needs downstream concurrency limits.

## Trigger contract

- Establish schedule, time zone, maximum run duration, missed-run behavior, and replica count before choosing an implementation. Enable `@EnableScheduling` once.
- Spring cron has **six fields** (including seconds). Specify an explicit time zone rather than relying on the host default, and test daylight-saving transitions when the business contract uses local time.
- Fixed delay measures from completion; fixed rate follows a start-time cadence. Neither provides a cluster-wide lock. Adding `@Async` detaches completion from the trigger and can allow overlapping runs; configure an explicit bounded `TaskScheduler` pool instead of assuming single-threaded scheduling prevents overlap.
- Keep the scheduling adapter thin and disabled-by-default where destructive or environment-specific jobs exist; delegate bounded batch claiming and transaction boundaries to a separate service, avoiding one transaction over an unbounded scan or remote call.

## Replicas and ShedLock coordination

Every application replica registers `@Scheduled` triggers. Decide whether all replicas may claim disjoint persisted items or at most one replica should run at a time. Reuse established coordination such as **ShedLock** rather than inventing a JVM boolean lock or raw `SETNX`.

When using **ShedLock**:

- Enable `@EnableSchedulerLock(defaultLockAtMostFor = ...)` once alongside `@EnableScheduling` and configure the `LockProvider` matching the project's datastore (for example `MongoLockProvider` for MongoDB or `JdbcTemplateLockProvider` for SQL; confirm required collection/table, unique index, and write concern/permissions).
- Annotate scheduled methods with `@SchedulerLock(name = ..., lockAtMostFor = ..., lockAtLeastFor = ...)` using unique, stable lock names across the cluster. Because ShedLock is proxy-based, self-invocation bypasses locking; call `LockAssert.assertLocked()` inside critical jobs when misconfiguration must fail fast.
- Size `lockAtMostFor` strictly larger than the worst-case normal execution duration so the lock does not expire mid-run (with a safety ceiling for crashed nodes), and set `lockAtLeastFor` to prevent fast jobs from re-running across replicas due to minor clock skew.
- Remember ShedLock is a **best-effort lock, not a distributed transaction or exactly-once guarantee**: if a JVM pauses or exceeds `lockAtMostFor`, a second replica can start while the first is still running. Pair locks with idempotent effects and fencing/atomic state claims on the protected resource.
- Spring's in-process scheduler and ShedLock do not replay missed fires after downtime; persist progress and retry intent for mandatory work.

## Operations and verification

- Set runtime and I/O limits; observe last successful completion, duration, failures, and backlog age with bounded metric labels. Ensure graceful shutdown policies account for in-flight work.
- Test cron parsing and disabled configuration without wall-clock sleeps; inject a `Clock` into time-dependent work. Add integration tests against the real lock store (MongoDB/SQL Testcontainer) for competing locks, `LockAssert`, lease expiry, and partial failure where coordination is changed.

## Gotchas

- Using a five-field Unix cron instead of Spring's six-field cron.
- Assuming `@Scheduled` runs once across replicas or adding `@Async` to hide a slow job.
- Setting `lockAtMostFor` shorter than real job duration or omitting `LockProvider` index/table setup.
- Assuming ShedLock provides exactly-once execution without idempotency or fencing.
- Relying on `Thread.sleep` instead of an injected `Clock` in tests.

Adapted from [rrezartprebreza/spring-boot-skills `scheduled-tasks`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/scheduled-tasks) ([MIT](LICENSE)). See [Boot scheduling reference](https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html), [Framework scheduling](https://docs.spring.io/spring-framework/reference/integration/scheduling.html), and [ShedLock documentation](https://github.com/lukas-krecan/ShedLock).
