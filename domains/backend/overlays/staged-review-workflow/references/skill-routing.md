# Backend Skill Routing

Use only skills that provide direct evidence for the reviewed backend change.

- Language and framework specialists are selected from the domain catalog and the actual dependencies in scope.
- For relevant changes, select `spring-boot`, `spring-modulith-architecture`, `flamingock`, `grpc-java`, `mapstruct`, or `spring-data-mongodb` according to the actual affected technology; select more than one when their concerns overlap.
- Include the applicable `grpc-java` references for affected schema or RPC contracts, and the `spring-modulith-architecture` module verification reference when module wiring or event delivery changes. Do not select specialists merely because the dependencies are installed.
- Baseline review always covers correctness, error handling, security, data integrity, API contracts, concurrency, and maintainability.
- Unit-test-only findings are excluded unless they describe a concrete defect or unmet requirement.
- Do not claim framework or library behavior unless the inspected source and pinned dependency files support it.
