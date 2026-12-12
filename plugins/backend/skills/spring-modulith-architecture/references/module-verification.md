# Verify Spring Modulith boundaries and runtime behavior

Adapted from Juan Antonio Breña Moral's Plinth Spring Modulith reference. This version omits the upstream fixed Maven workflow and uses the project's pinned dependencies and available tests.

## Module boundaries

For a dependency on a secondary API, establish the producer's named interface and the consumer's allowed dependency. For example, with the default discovery model and module ID `catalog`:

```java
// catalog/spi/package-info.java
@org.springframework.modulith.NamedInterface("spi")
package com.acme.shop.catalog.spi;
```

```java
// ordering/package-info.java
@org.springframework.modulith.ApplicationModule(allowedDependencies = "catalog :: spi")
package com.acme.shop.ordering;
```

Run the existing `ApplicationModules.verify()` test to check the resulting model for cycles, internal accesses and explicit dependency violations. If an open module or custom discovery strategy is in play, verify what the configured model exposes before claiming a violation.

## Module integration tests and events

- Use `@ApplicationModuleTest` in the affected module to verify wiring and behavior at its API. Start with standalone bootstrap; include direct dependencies or all dependencies only when the scenario needs them. If the test needs a bean defined outside its scope, check whether the dependency is intentional before expanding the test context.
- Use `PublishedEvents` for a publication assertion and `Scenario` when the contract requires eventual delivery or an observable state change. Assert the relevant payload or effect, not just that some event appeared. `Scenario` stimuli use a separate transaction; arrange committed setup data and clean up committed side effects explicitly when rollback does not cover them.
- For transactional listeners, trace the publishing transaction, listener phase, async configuration and whether the configured publication registry records and completes delivery. If the change affects retries or restart recovery, verify the failure path using the actual registry and transaction setup, including duplicate delivery if a side effect can succeed before completion is recorded.

Sources: [Spring Modulith testing](https://docs.spring.io/spring-modulith/reference/testing.html) and [Spring Modulith events](https://docs.spring.io/spring-modulith/reference/events.html).
