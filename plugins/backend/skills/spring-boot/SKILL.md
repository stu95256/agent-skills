---
name: spring-boot
description: Implement, debug, or review Java applications using Spring Boot 4 and Spring Framework 7, including configuration, web endpoints, dependency injection, and tests.
---

# Spring Boot and Framework

Inspect the build, effective dependency versions, Java version, starters, application conventions and existing tests first. Preserve the installed Boot and Framework versions; do not upgrade or migrate unless requested. Verify version-specific APIs and configuration against the matching official documentation.

- Follow the existing MVC or reactive stack, dependency injection and error handling; do not introduce another stack just because an example uses it.
- Validate inputs at the appropriate boundary and preserve API contracts. Check exception handling and transaction boundaries on changed code paths.
- For proxy-based transactions, caching and asynchronous execution, examine invocation paths and configuration rather than assuming an annotation is effective on self-invocation.
- Boot 4 migration is a separate task: check its official migration guide, managed dependencies, Jackson and test changes against the actual version; do not mechanically replace imports or starters.
- Run focused tests and the relevant project build; choose integration tests where configuration and framework behavior matter.

Sources: [Spring Boot reference](https://docs.spring.io/spring-boot/reference/), [Spring Framework reference](https://docs.spring.io/spring-framework/reference/), [Boot 4 migration guide](https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-4.0-Migration-Guide).
