---
name: problem-details-rfc9457
description: Implement or review HTTP exception mapping and RFC 9457 Problem Details error responses in Spring Boot 4 (MVC or WebFlux), including validation errors, security filter vs method-security handlers, and safe redaction.
---

# Problem Details (RFC 9457)

Inspect existing `@RestControllerAdvice`, OpenAPI error schemas, security entry points, and API tests first. Keep one consistent error policy per API—preserve an existing legacy error contract unless migration to RFC 9457 is requested. Success DTOs or envelopes can coexist with Problem Details errors because RFC 9457 specifies error representations only.

## Enable and map exceptions

- Enable Spring's built-in Problem Details support matching the active stack: `spring.mvc.problemdetails.enabled=true` (servlet MVC) or `spring.webflux.problemdetails.enabled=true` (WebFlux). Do not mix servlet and reactive handlers.
- Extend `ResponseEntityExceptionHandler` in `@RestControllerAdvice` so Spring framework exceptions (malformed JSON, unsupported media type, missing parameter, `MethodArgumentNotValidException`, `HandlerMethodValidationException`) preserve proper HTTP statuses and `application/problem+json` formatting.
- Map domain exceptions explicitly to declared HTTP statuses and stable machine-readable error codes without leaking database, infrastructure, or stack-trace messages. For framework-free domains, map domain exceptions in the web adapter rather than coupling domain types to HTTP status classes.
- Handle validation failures (`400`) with null-safe field/parameter violation details, and map unexpected failures to a generic `500` while logging the full exception server-side only.
- Distinguish security boundaries:
  - Filter-chain authentication/authorization failures bypass `@RestControllerAdvice`; configure `AuthenticationEntryPoint` (`401`) and `AccessDeniedHandler` (`403`) to emit matching `application/problem+json` payloads.
  - Method-security (`@PreAuthorize`) throws `AccessDeniedException` inside the dispatcher; ensure advice maps it to `403` rather than letting a generic `Exception` catch-all turn it into `500`.

## RFC 9457 response contract

```json
{
  "type": "https://api.example.com/errors/order_not_found",
  "title": "Not Found",
  "status": 404,
  "detail": "Order not found",
  "instance": "/api/orders/123",
  "errorCode": "ORDER_NOT_FOUND"
}
```

- Use project-owned, stable URIs for custom `type` values; `type` is optional and defaults to `about:blank` (whose `title` should match the HTTP status phrase).
- Ensure the HTTP response status and body `status` agree, `Content-Type` is `application/problem+json`, and machine-readable extensions (`errorCode`, `violations`) are stable so clients never parse human-readable `detail` strings.

## Verification and gotchas

- Test actual HTTP responses for domain errors (`404`/`409`/`422`), validation errors (`400`), malformed JSON/method-not-allowed, unexpected `500` (asserting no stack trace or internal message leaks), and both filter-level `401`/`403` and `@PreAuthorize` `403`.
- Common mistakes: forcing Problem Details onto a legacy API unasked, relying on controller advice for security filter errors, letting `@PreAuthorize` fall into an `Exception` 500 handler, or returning raw internal exception messages in 500 responses.

Adapted from [rrezartprebreza/spring-boot-skills `problem-details-rfc9457`](https://github.com/rrezartprebreza/spring-boot-skills/tree/e148bbe77c7a98305769e38abbe20002cee63c6f/skills/spring-boot-4/problem-details-rfc9457) ([MIT](LICENSE)). See [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) and [Spring MVC error responses](https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-ann-rest-exceptions.html).
