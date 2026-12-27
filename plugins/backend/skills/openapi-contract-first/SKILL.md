---
name: openapi-contract-first
description: Implement, configure, or review contract-first OpenAPI 3.x APIs in Java and Spring Boot using OpenAPI Generator (Maven or Gradle), covering spec quality, breaking-change safety, generated API interfaces/DTOs, validation, and error contract alignment.
---

# OpenAPI Contract-First (Java / Spring Boot)

The OpenAPI specification (`3.0.x` or `3.1.x`) is the source of truth. Generate **API interfaces and DTOs at build time** (never commit or hand-edit generated sources), then implement controllers, mapping, business logic, and tests against the generated contract.

Inspect `pom.xml` or `build.gradle(.kts)`, effective Spring Boot and Jackson versions, pinned `openapi-generator` version, existing spec paths, and established persistence/error/security conventions first. Never upgrade Spring Boot or switch build tools implicitly.

## 1. Review and evolve the OpenAPI contract

- Verify unique `operationId`s (generated method names), consistent `tags` (generated API interfaces), reusable `components/schemas`, explicit `required` lists, validation constraints (`minLength`, `maximum`, `pattern`), error responses, and `securitySchemes`.
- For changes to an existing spec or API surface, read [OpenAPI contract review](references/openapi-contract-review.md) to check backward compatibility, schema evolution, base-path alignment, and generated code impact before editing implementation code.
- Fix contract defects in the OpenAPI document rather than patching generated classes or silently diverging in controllers.

## 2. Configure OpenAPI Generator (Maven or Gradle)

Pin `openapi-generator` in a build property and verify version-specific flags against the installed generator release (`useSpringBoot4` and `useJackson3` require `7.20+`).

Key Spring generator options:

- **Spring Boot 4 vs 3**: Boot 4 requires `useSpringBoot4=true` and `useJackson3=true` (when using Jackson 3); Boot 3 drops both (`useSpringBoot3=true` is the default).
- **Interface style**: prefer `interfaceOnly=true` with `skipDefaultInterface=true` and `generateSupportingFiles=false` so `@RestController` classes simply `implements <Tag>Api` and inherit mappings/validation annotations. If the project uses `delegatePattern=true`, keep `skipDefaultInterface=false`, generate only `ApiUtil.java` as a supporting file (to avoid generating a duplicate `@SpringBootApplication` main class), and keep `apiPackage` under the component-scan root so generated `<Tag>ApiController` beans are registered.
- **Request-parameter validation**: on Boot 3.2+/4 (Framework 6.1+), set `useSpringBuiltInValidation=true` so MVC handles constrained query/path parameters via `HandlerMethodValidationException` instead of type-level AOP `@Validated`. Ensure `spring-boot-starter-validation` is on the classpath for generated `jakarta.validation` annotations.
- **Base paths**: `requestMappingMode=api_interface` places class-level base-path mappings on the interface. When `servers` declares a prefix (e.g. `/v1`), verify the effective runtime path and do not duplicate the prefix in controller `@RequestMapping`, `server.servlet.context-path`, or gateway rewrites.
- **Annotations and nullability**: use `documentationProvider=none` and `annotationLibrary=none` unless the project explicitly serves springdoc/swagger UI. Keep `openApiNullable=false` unless PATCH endpoints explicitly require `JsonNullable` three-state semantics (absent vs explicit `null` vs value).
- **Model naming and mappings**: use `modelNameSuffix` (e.g. `Dto`) when generated models would collide with domain types, and use `importMappings`/`typeMappings` only for deliberate shared types.

## 3. Implement against the generated contract

- Keep controllers thin and map between generated DTOs and domain/persistence models explicitly (using MapStruct or the project's established mapper pattern); do not expose persistence documents/entities directly.
- Align `@RestControllerAdvice` error handling with the spec's declared error status codes, media types, and response schemas, including `MethodArgumentNotValidException` (body) and `HandlerMethodValidationException` (query/path on Boot 3.2+/4). Return RFC 9457 `ProblemDetail` only when declared by the API contract.
- Enforce `securitySchemes` and operation-level authorization in the security configuration; do not enable `useSpringSecurityPreAuthorize` unless scopes/expressions match the project's security model.

## 4. Verify contract and implementation

- Run the project's normal build (`./mvnw verify` or `./gradlew build`) to regenerate sources and verify compilation.
- Test every changed operation for happy paths, invalid request bodies, invalid query/path parameters, missing resources, and declared error content types and schemas; verify non-root base paths end-to-end.
- For staged/branch review, use the enclosing workflow's finding gate: report evidenced contract breaks, spec-to-runtime mismatches, or broken validation/error shapes rather than stylistic preferences.

Adapted from [Awesome Copilot's OpenAPI to Java Spring Boot](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/openapi-to-application-java-spring-boot) ([MIT](LICENSE)). See [OpenAPI Specification](https://spec.openapis.org/oas/latest.html) and [OpenAPI Generator Spring docs](https://openapi-generator.tech/docs/generators/spring/).
