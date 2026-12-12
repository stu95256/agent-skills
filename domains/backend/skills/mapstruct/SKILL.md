---
name: mapstruct
description: Implement, troubleshoot, or review Java MapStruct mapper generation, configuration, conversions, and partial update behavior.
---

# MapStruct

Inspect the MapStruct version, Maven or Gradle annotation processor setup, compiler, Lombok or other processor integration, existing mapper configuration and generated sources. Use the matching reference guide rather than assuming the latest API.

- Match the project's component model and injection strategy. Diagnose processor configuration and generated implementation before adding handwritten mapping or changing dependencies.
- Make conversions, nested paths, qualifiers and unmapped-field policy explicit where ambiguity or data loss matters; avoid silently exposing entity fields in API DTOs.
- For `@MappingTarget` updates, distinguish null source properties, missing fields and null collections; apply the configured null strategies to the actual patch contract. A null value alone does not necessarily represent field absence.
- Check collection, enum, builder, constructor and cyclic graph behavior for the installed version. Do not assume reverse mapping is lossless.
- Compile through the project's normal build and test meaningful mappings, including nulls, ignored or sensitive fields and update behavior.

Source: [MapStruct reference guide](https://mapstruct.org/documentation/reference-guide/).
