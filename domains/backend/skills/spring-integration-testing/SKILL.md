---
name: spring-integration-testing
description: Write, optimize, or review Spring Boot 4 and Spring Framework 7 slice and integration tests using JUnit Jupiter, AssertJ, MockMvcTester, RestTestClient, @MockitoBean, and Testcontainers 2.x with @ServiceConnection or @DynamicPropertySource.
---

# Spring Integration Testing

Inspect the project's effective Spring Boot version, test starters, JUnit version, Testcontainers version (1.x vs 2.x), build tool (Maven Surefire/Failsafe or Gradle test tasks), and existing test conventions first. Preserve pinned versions and assertion style; do not upgrade dependencies implicitly.

## Detect Spring Boot 4 vs 3 differences

| Concern | Spring Boot 3.x | Spring Boot 4.x |
|---|---|---|
| JUnit | JUnit 5 (Jupiter) | JUnit 6 by default (Jupiter annotations keep working; JUnit 4 deprecated) |
| Mock beans | `@MockitoBean` / `@MockitoSpyBean` (3.4+, `@MockBean` deprecated) | `@MockitoBean` / `@MockitoSpyBean` only (`@MockBean` removed) |
| Test starters | `spring-boot-starter-test` covers slices | Modular: add technology test starters (`spring-boot-starter-webmvc-test`, `spring-boot-starter-data-mongodb-test`, etc.) |
| Slice imports | `org.springframework.boot.test.autoconfigure...` | Technology packages (e.g. `org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest`) |
| HTTP integration client | `TestRestTemplate` / `MockMvcTester` | `RestTestClient` (`@AutoConfigureRestTestClient`) / `MockMvcTester` |
| Testcontainers | 1.x artifact/package names | 2.x `testcontainers-*` artifacts and per-module packages |

Read [Boot 4 testing and slices](references/boot4-and-slices.md) for modular starters, slice selection, and `RestTestClient`/`MockMvcTester` details.

## Choose the narrowest trustworthy test layer

- **Plain unit test (no Spring context)**: pure domain logic, mappers, validation rules, and state machines.
- **Web slice (`@WebMvcTest` / `@WebFluxTest`)**: controller routing, validation, serialization, and `@RestControllerAdvice` error contracts using `MockMvcTester` or `WebTestClient` with `@MockitoBean` for collaborators.
- **Persistence slice (`@DataMongoTest` / `@DataJpaTest` / `@DataJdbcTest`)**: repository queries, custom converters, indexes, and persistence semantics against a real containerized database—never replace production database semantics with an incompatible in-memory substitute.
- **Client / JSON slice (`@RestClientTest`, `@JsonTest`)**: external HTTP client serialization/error mapping and Jackson contracts.
- **Full integration (`@SpringBootTest`)**: cross-layer wiring, security filter chains, transactions, migrations, messaging (NATS/Kafka), and end-to-end HTTP/gRPC behavior.

## Testcontainers, isolation, and speed

Read [Testcontainers and context caching](references/testcontainers-and-context.md) when adding containers, configuring `@ServiceConnection` / `@DynamicPropertySource`, or diagnosing slow test suites.

- Pin container image tags to match the production major version (never `latest`) and never bind fixed host ports.
- Prefer `@ServiceConnection` on supported containers (`MongoDBContainer`, `PostgreSQLContainer`, etc.) and `@DynamicPropertySource` for custom `GenericContainer` setups (such as NATS with `--js`).
- Share containers across tests and isolate **test data** per test (clean collections/tables, unique subjects/streams, or unique IDs) rather than restarting containers or scattering `@DirtiesContext`.
- Keep `@ActiveProfiles`, `@TestPropertySource`, and `@MockitoBean` combinations consistent so Spring's TestContext cache is reused instead of booting a new context per test class.

## Verification

- Verify that `*IT` or tagged integration tests are actually executed by the project's configured build task (e.g. Maven Failsafe bound to `integration-test`/`verify` or a dedicated Gradle `integrationTest` task) and not silently skipped.
- Test happy paths, boundary/validation failures, and concurrency or failure/rollback paths relevant to the change.

Adapted from [Awesome Copilot's Spring Boot Testing](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/spring-boot-testing) and [Java Testcontainers](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/java-testcontainers) ([MIT](LICENSE)). See [Spring Boot testing reference](https://docs.spring.io/spring-boot/reference/testing/spring-boot-applications.html) and [Testcontainers for Java](https://java.testcontainers.org/).
