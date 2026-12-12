---
name: grpc-java
description: Implement or review Java and Spring gRPC services and clients, including .proto schema evolution, mixed-version compatibility, generated code and RPC behavior.
---

# Java gRPC and Protobuf contract review

Identify the affected services, callers, pinned code generator and runtime, and build tasks. Use the installed Java integration: Spring gRPC, plain grpc-java and third-party Spring starters are not interchangeable.

## Schema and generated API changes

1. Compare the base and proposed schema by fully qualified symbol. Identify changed tags, names, types, cardinality, presence, enum values, service paths, streaming modes and code-generation options.
2. Evaluate the affected dimensions separately: binary wire, named formats such as ProtoJSON or HTTP transcoding, generated Java source, and observable RPC behavior. Read [Protobuf compatibility](references/protobuf-compatibility.md) for schema changes. A wire-safe rename can still break a caller that uses the old accessor or JSON name.
3. Trace the supported old-writer/new-reader and new-writer/old-reader paths, including persisted messages, read-modify-write and rollback if in scope. Identify which release or value constraint makes a rollout safe. Check actual callers, fixtures, generated accessors and descriptor baselines; do not assume an encoding or deployment model.

## Service, client and transport changes

- Read [gRPC contract review](references/grpc-contract-review.md) for changed RPC identity, deadlines, status, retries, streaming or transport policy. Match retry behavior to idempotency and check server-side cancellation on long-running work.
- For Java, verify that observers terminate once, streams respect flow control, and managed channels follow the application's lifecycle. Check TLS, authorization and interceptor placement on the affected path.
- Use the project's pinned code-generation, contract and service/client tasks when available. Do not claim a check passed without running it. For staged/branch review, use the enclosing workflow's finding gate and output: report only an evidenced regression, and distinguish missing evidence from a confirmed break.

Adapted from [Awesome Copilot's Protobuf/gRPC API Review](https://github.com/github/awesome-copilot/tree/661f6a79af554bc8dde726805b757a35b3a6224a/skills/protobuf-grpc-api-review) ([MIT](LICENSE)). Java references: [gRPC Java](https://grpc.io/docs/languages/java/), [Spring gRPC](https://docs.spring.io/spring-grpc/reference/).
