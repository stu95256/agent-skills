---
name: spring-modulith-architecture
description: Design, implement, test, or review Spring Modulith application modules and Java architecture boundaries using jMolecules or ArchUnit.
---

# Verify Spring Modulith and Java architecture boundaries

Start from the application's effective Spring Boot, Modulith, jMolecules and ArchUnit versions and normal Maven or Gradle tasks. Inspect only the architecture mechanisms actually used. Do not upgrade dependencies or adopt a new package structure just to match an example.

1. **Model the affected modules.** Identify the actual discovery strategy, module IDs, public APIs, internals, open modules, named interfaces and allowed dependencies. Trace the changed dependency in that model and validate it with `ApplicationModules.of(Application.class).verify()` where applicable. Do not assume every `public` Java type is a module API.
2. **Identify the enforcement mechanism.** For jMolecules, distinguish annotations and types from the rules enabled by the installed verification integration. For custom ArchUnit rules, verify that the import scope includes the affected classes and that the rule selects a nonempty subject. Do not fix a violation by narrowing the test scope or opening a module unless the boundary change is intentional.
3. **Verify runtime behavior separately.** A valid dependency graph does not prove module startup or event delivery. For affected wiring and events, read [module and event verification](references/module-verification.md) and choose the smallest module test that proves the contract and the relevant failure path. Run the project's affected architecture/module tests when available; a review finding requires evidence of the violated rule or runtime behavior, not just a package naming preference.

Adapted from [Plinth Spring Modulith](https://github.com/jabrena/plinth/tree/f62baf1c56dde5afa63927cba5d03e067b5c53a6/skills/305-frameworks-spring-boot-modulith) ([Apache-2.0](LICENSE)). See [Modulith verification](https://docs.spring.io/spring-modulith/reference/verification.html), [jMolecules](https://github.com/xmolecules/jmolecules) and the [ArchUnit guide](https://www.archunit.org/userguide/html/000_Index.html).
