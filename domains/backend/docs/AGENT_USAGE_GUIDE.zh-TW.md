# Backend Agent Usage

The backend plugin contains shared staged/branch review and commit/PR workflows, the shared `code-review-and-quality` baseline, Backend Review and its review workers, and 17 backend-specific skills: Spring Boot, Spring Modulith architecture, Flamingock, gRPC Java, MapStruct, Spring Data MongoDB, NATS JetStream, OpenAPI contract-first, Spring integration testing, scheduled tasks (with ShedLock), JaVers audit, core resilience retry, idempotency patterns, Spring observability, RFC 9457 Problem Details, security audit logging, and API contract testing. It does not include the VS Code skill-authoring coordinator. Skills are selected for relevant tasks and do not change project dependencies by themselves.

## 選擇審查強度

在最上層選擇 `Backend Review`，指定 `staged review` 或 `branch review topic into master`。兩者只讀固定快照，排除工作目錄改動。

- Deep 為預設，例如 `/branch-review-workflow target master`。每個範圍至少兩位獨立審查者，並驗證全部覆蓋。
- 指定 `light` 或 `輕量` 使用輕量模式，例如 `/staged-review-workflow light`。每個必要技能與範圍至少一人。獨立驗證全部候選問題及高風險或拆分重派的覆蓋範圍。
- `Quick staged review` 由目前的 agent 直接檢查，免裝 Extension，不產生正式核准。

Deep 及輕量模式需要 [Review Dispatcher](../../../extensions/review-dispatcher/README.md)。缺少必要能力時回報 `Incomplete`。參考[審查契約](../../../shared/skills/staged-review-workflow/references/review-contract.md)與[後端選擇規則](../overlays/staged-review-workflow/references/skill-routing.md)。
