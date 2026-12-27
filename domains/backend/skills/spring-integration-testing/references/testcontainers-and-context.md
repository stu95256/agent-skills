# Testcontainers 2.x and Context Caching

Adapted from Awesome Copilot's Spring Boot Testing and Java Testcontainers references. See [license](../LICENSE).

## Testcontainers 2.x Essentials

- **Artifact naming**: Testcontainers 2.x prefixes module artifacts with `testcontainers-` (`testcontainers-junit-jupiter`, `testcontainers-mongodb`, `testcontainers-postgresql`, etc.), while core remains `org.testcontainers:testcontainers`. Align versions with the Boot BOM or `org.testcontainers:testcontainers-bom`.
- **Package & generics**: module container classes moved into per-module packages (for example `org.testcontainers.mongodb.MongoDBContainer`, `org.testcontainers.postgresql.PostgreSQLContainer`) and dropped self-referencing generics (`MongoDBContainer`, not `MongoDBContainer<?>`). Core classes (`GenericContainer`, `Network`, `wait.strategy.*`) stay under `org.testcontainers.containers`.
- **JUnit 4 removed**: Testcontainers 2.x targets JUnit Jupiter only.
- **Docker Compose**: prefer `ComposeContainer` (Compose v2) over `DockerComposeContainer`.

## Wiring Containers into Spring Boot

- **Preferred (`@ServiceConnection`)**: declare a `@Bean @ServiceConnection` container in a shared `@TestConfiguration` imported via `@Import(...)` so Spring Boot wires connection details automatically and reuses the container across test classes sharing that configuration.
- **Custom / broker containers (`@DynamicPropertySource`)**: for services without built-in `@ServiceConnection` support (such as a NATS JetStream `GenericContainer<>("nats:2.10-alpine").withCommand("-js").withExposedPorts(4222)`), set a real wait strategy (log/port/HTTP health) and register dynamic properties from `getHost()` and `getMappedPort(...)`.
- **Image pinning**: always pin explicit image tags matching production major versions; never use `latest` or hardcode host ports.

## Lifecycle and Data Isolation

- Prefer sharing one container across the test suite (singleton holder or `@TestConfiguration` bean) and isolating **data** between tests rather than restarting containers per test method.
- For MongoDB or NATS tests, clean affected collections/streams or isolate via per-test IDs/subjects/prefixes in `@BeforeEach` / `@AfterEach`; never rely on test execution order.
- Avoid putting secrets or production credentials in test containers.

## Spring TestContext Caching

Spring caches application contexts by configuration key (`@ContextConfiguration`, `@ActiveProfiles`, `@TestPropertySource`, `@MockitoBean`, `@TestConfiguration`, `@WebAppConfiguration`).

- Group tests under a small, consistent set of profiles and `@TestConfiguration` classes rather than adding unique `@TestPropertySource` or `@MockitoBean` declarations on every test class.
- Avoid `@DirtiesContext` unless a test genuinely mutates container/bean state that cannot be reset via test data cleanup.
- Inspect cache behavior with `logging.level.org.springframework.test.context.cache=DEBUG` when integration suites grow slow.
