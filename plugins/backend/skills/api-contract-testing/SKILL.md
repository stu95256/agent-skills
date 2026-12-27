---
name: api-contract-testing
description: Implement or review consumer/provider HTTP and messaging contract tests in Spring Boot 4 (Spring Cloud Contract or Pact), covering stub generation, backward compatibility, security/broker boundaries, and verification.
---

# API Contract Testing

Inspect the effective Spring Boot and Spring Cloud versions, existing contract framework (Spring Cloud Contract vs Pact), build tool (Maven or Gradle), consumers, and stub-publishing workflow first. Do not introduce a second contract framework alongside an established one without a clear requirement.

OpenAPI schema validation and consumer-driven contract tests solve different problems: an OpenAPI document validates schema syntax, while consumer-driven contract tests verify actual consumer expectations against the real provider HTTP/messaging adapter.

## Version alignment

- Align the Spring Cloud release train and Spring Cloud Contract version (5.x for Boot 4) via the project's BOM, and match the verifier plugin version.
- Use Boot 4 modular MVC/WebFlux test starters and Boot 4 package imports for generated base tests rather than Boot 3 imports.

## Producer and consumer workflow

1. **Capture real consumer expectations**: specify method, path, headers, response status, required payload fields, and relevant error/validation/denied cases with bounded matchers—never reduce checks to status-only or "any string".
2. **Test the real provider adapter**: run generated producer tests against the real controller/serialization/advice layer (mocking only the business boundary where appropriate). Mocks that bypass production mapping cannot prove provider compliance.
3. **Publish versioned stubs only after producer tests pass**: never rely on mutable `latest` or `SNAPSHOT` stubs as the sole release gate, and never publish contracts/stubs without explicit authorization.
4. **Verify consumers against exact stubs**: a green provider build alone does not establish consumer compatibility. Test old supported consumers against candidate provider contracts before shipping breaking changes, and never silently regenerate consumer expectations to hide a regression.

## Security and messaging boundaries

- Use synthetic identities and data. Standalone contract tests often bypass real security filter chains—keep separate integration tests for authentication, CSRF, and tenant/resource ownership rather than disabling production security.
- For messaging contracts (NATS/Kafka/AMQP), verify headers, schema, and payload separately from broker delivery, ordering, retries, and dead-letter handling; a generated message fixture does not prove broker semantics.

## Verification and gotchas

- Run the project's build/verification task and inspect the actual generated test results (not only stub packaging). Confirm a negative mutation (wrong status, missing required field, changed type) fails the generated assertions.
- Common mistakes: publishing stubs without running producer tests, asserting only HTTP 200, updating expectations to mask a breaking change, or treating contract tests as a substitute for security or broker integration tests.

Adapted from [rrezartprebreza/spring-boot-skills `api-contract-testing`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/api-contract-testing) ([MIT](LICENSE)). See [Spring Cloud Contract reference](https://docs.spring.io/spring-cloud-contract/reference/getting-started/first-application.html) and [Spring Cloud release compatibility](https://spring.io/projects/spring-cloud#overview).
