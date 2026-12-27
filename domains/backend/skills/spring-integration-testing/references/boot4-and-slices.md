# Spring Boot 4 Testing and Slices

Adapted from Awesome Copilot's Spring Boot Testing references. See [license](../LICENSE).

## Spring Boot 4 Modular Test Starters and APIs

- **Modular starters**: in Boot 4, `spring-boot-starter-test` no longer bundles every technology slice. Add the matching test starter (`spring-boot-starter-webmvc-test`, `spring-boot-starter-data-mongodb-test`, `spring-boot-starter-restclient-test`, `spring-boot-starter-data-jpa-test`, etc.) and `spring-boot-testcontainers` as needed.
- **Slice imports**: verify exact package imports against the installed Boot 4 version (for example `org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest`) rather than copying Boot 3 `org.springframework.boot.test.autoconfigure.*` imports.
- **`@MockitoBean` / `@MockitoSpyBean`**: replace removed `@MockBean` / `@SpyBean`. Spring Framework 7 also supports mocking non-singleton (prototype) beans.
- **`RestTestClient`**: Boot 4's replacement for deprecated `TestRestTemplate` in `@SpringBootTest(webEnvironment = WebEnvironment.RANDOM_PORT)` tests (pair with `@AutoConfigureRestTestClient`).
- **`MockMvcTester`**: fluent AssertJ-integrated alternative to classic `MockMvc` for `@WebMvcTest` and servlet integration tests.
- **`@Nested` extension context scope**: Spring Framework 7 defaults `SpringExtension` context storage to test-method scope; if legacy `@Nested` tests depend on class-scoped state, opt in explicitly with `@SpringExtensionConfig(useTestClassScopedExtensionContext = true)`.

## Slice Selection Matrix

| Target behavior | Recommended slice / setup | Notes |
|---|---|---|
| Controller routing, validation, status, error advice | `@WebMvcTest` + `MockMvcTester` | Mock services with `@MockitoBean`; check whether security filters are included |
| Reactive HTTP endpoints / SSE | `@WebFluxTest` + `WebTestClient` | Use `StepVerifier` for reactive pipelines |
| MongoDB repositories, queries, converters, indexes | `@DataMongoTest` + `MongoDBContainer` | Verify replica-set requirement if testing multi-document transactions |
| SQL repositories, queries, schema constraints | `@DataJpaTest` / `@DataJdbcTest` + real DB container | Avoid H2 when testing engine-specific SQL, locks, or constraints |
| Outbound `RestClient` / HTTP interface clients | `@RestClientTest` + `MockRestServiceServer` | Verify headers, error mapping, and timeouts |
| Jackson serialization/deserialization | `@JsonTest` | Verify Boot 4 / Jackson 3 field names, nullability, and date formats |
| Cross-layer wiring, security chain, migrations, brokers | `@SpringBootTest` + Testcontainers | Keep context configuration uniform to maximize context caching |

## Maven and Gradle Execution Pitfalls

- **Maven Failsafe**: declaring `maven-failsafe-plugin` only in `<pluginManagement>` causes `*IT` classes to be skipped silently. Bind `integration-test` and `verify` in `<build><plugins>` and run `./mvnw verify`.
- **Gradle**: check whether integration tests live in a separate source set / task (e.g. `integrationTest` or JUnit `@Tag("integration")`) so CI and local commands actually run them.
