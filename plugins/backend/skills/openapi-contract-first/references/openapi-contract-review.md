# OpenAPI Contract Review

Use this reference when reviewing or evolving an OpenAPI 3.0 / 3.1 specification and its generated Java/Spring Boot contract. See [license](../LICENSE).

## Breaking-Change Checklist

Compare the base and proposed OpenAPI specs across paths, parameters, schemas, responses, and security before approving or shipping changes:

- **Paths and operations**: removing or renaming a path, changing HTTP method, changing `servers` base path, or changing `operationId` (which breaks generated Java interfaces and clients).
- **Request compatibility**: adding a new required query/header/path parameter or required request body property, tightening constraints (`minLength`, `maxLength`, `minimum`, `maximum`, `pattern`), narrowing an enum, changing a field's type/format, or changing content type.
- **Response compatibility**: removing or renaming response fields, making a previously guaranteed field nullable/optional, adding unexpected enum values that strict clients cannot deserialize, changing HTTP status codes, or altering error payload shape/media type.
- **Security changes**: adding new required `securitySchemes` or scopes to an existing endpoint without a coordinated client rollout.

Prefer additive, backward-compatible changes (optional request fields with safe defaults, additive response fields, deprecation before removal).

## Spec Quality and Codegen Alignment

- **Schema reuse**: define shared DTOs, pagination wrappers, and error objects in `components/schemas` and reference via `$ref`; inline anonymous schemas produce unstable generated class names.
- **Nullability and PATCH**: verify how `nullable: true` (OAS 3.0) or `type: ["string", "null"]` (OAS 3.1) interacts with `openApiNullable`, Jackson 3 serialization, and partial update mappers.
- **Date/time and numeric formats**: specify explicit formats (`date`, `date-time`, `uuid`, `int64`, `decimal`/string for money) and verify the generator's `dateLibrary` and Jackson mapping match existing callers.
- **Required constructor order**: OpenAPI Generator emits constructors whose parameter order follows the generated required properties; changes in required property sets can break Java callers of generated DTOs even when JSON stays compatible.
- **Error contract completeness**: ensure 400 validation errors, 401/403 security errors, 404/409 domain errors, and 5xx shapes match what `@RestControllerAdvice` and security handlers actually return at runtime.

## Verification

- Validate spec syntax and code generation through the project's build task (and any pinned linter/diff tool such as Spectral or `oasdiff` if already installed in the project).
- Run controller slice and integration tests asserting HTTP status, `Content-Type`, full URI path (including server prefix), validation error payloads, and JSON field names.
