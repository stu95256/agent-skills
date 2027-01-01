# 前端三個 Workflow 的 Skill 取捨

2027-01-01，對照本地版本 `d2707f5`。這份研究不會載入 Agent，也沒有安裝候選 Skill。

**建議先保留現有 Skill 與角色數量。** 先驗證一件事：當需求中的錯誤真的發生，對應檢查能否發現？這個結果比多跑一輪通用審查更容易驗證。

## 選樣與判準

熱門程度用 Skills.sh 查詢時顯示的 Installs 篩選，數字會變動，無法據此推論正確率或獨立使用人數。另選官方工具、專門測試與審查流程，逐一讀原始指令。表中的 Agent、命令、模板和方法都標明用途，不全是可安裝 Skill。

| 熱門候選 | 顯示安裝數 | 專案決策 |
|---|---:|---|
| [grill-me](https://www.skills.sh/mattpocock/skills/grill-me) | 1.8M | 只借用問題依賴順序 |
| [Matt Pocock TDD](https://www.skills.sh/mattpocock/skills/tdd) | 1.4M | 沿用本地改編版 |
| [Web Design Guidelines](https://www.skills.sh/vercel-labs/agent-skills/web-design-guidelines) | 1.0M | 已有，限相關變更 |
| [Superpowers TDD](https://www.skills.sh/obra/superpowers/test-driven-development) | 329K | 借用失敗原因驗證 |
| [Playwright CLI](https://www.skills.sh/microsoft/playwright-cli/playwright-cli) | 254.9K | 有瀏覽器驗收需求且環境允許才評估 |
| [Webapp Testing](https://www.skills.sh/anthropics/skills/webapp-testing) | 248K | 與瀏覽器測試路線重疊，不疊加 |

候選必須補到明確缺口、有可重現的成功條件、符合既有權限。能靠既有欄位、條件式參考或控制器處理，就不增加常駐 Prompt 或獨立 Agent。

## Design：把模糊處變成能區分結果的例子

| 實際讀取的來源 | 與現況比較及取捨 |
|---|---|
| [grill-me 入口](https://github.com/mattpocock/skills/blob/main/skills/productivity/grill-me/SKILL.md) → [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md)、[Superpowers brainstorming](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md) | 上游入口轉交另一個 Skill。只借用先解前置決策的排序，保留既有「先查 MCP 再問一題」。不另外開訪談或建立第二份設計文件。 |
| [Figma design-to-code](https://github.com/figma/mcp-server-guide/blob/main/skills/figma-design-to-code/SKILL.md)、[Code Connect](https://github.com/openai/plugins/blob/main/plugins/figma/skills/figma-code-connect/SKILL.md) | 現有流程已比對節點、截圖、變體、元件映射。若已有映射與專案元件用法矛盾，記錄差異再討論。不要自動新增映射、寫檔或向外傳送回饋。 |
| [Figma Spec](https://github.com/figma/mcp-server-guide/blob/main/skills/figma-spec/SKILL.md) | 只有指定文件確有原生規格、授權範圍與唯讀工具都支援時，才將對應規格節點當成另一項證據。不能從畫面猜 API 規則。 |
| [Cucumber Example Mapping 方法](https://cucumber.io/blog/bdd/example-mapping-introduction/) | 最值得試。針對有歧義的規則，補一個能排除另一種解讀的例子。沿用既有決策、證據及驗收欄位，無須新增 Gherkin 檔或 BDD 框架。 |

具體例子：訂單畫面顯示空清單。先查 API client、全域錯誤處理和需求。若成功回傳空陣列與請求逾時的畫面仍無法確定，只問「逾時後要保留上次結果並提示重試，還是改顯示錯誤頁？」。若專案已明確處理，直接引用依據。例子不得自行變成產品要求。

沿用 [Design](../../../workflows/design/skills/frontend-design-workflow/SKILL.md) 與 [API 分析](../../../workflows/design/skills/frontend-api-analysis/SKILL.md)。[Plan 範例](../../../workflows/implementation/docs/implementation-v2/plan.example.json) 已有 `source / expected / counterexample / check`，Plan 可以承接核准例子，不需要第二份驗收清單。

## Implementation：先確認測試能偵測反例

| 實際讀取的來源 | 與現況比較及取捨 |
|---|---|
| [Matt Pocock TDD](https://github.com/mattpocock/skills/blob/main/skills/engineering/tdd/SKILL.md)、[Superpowers TDD](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md) | 前者逐行為驗證公開介面，要求預期值與 mock 具備獨立依據，當前上游把重構移到 Review。後者強調先看到預期失敗，對先寫程式碼要求重新開始。保留[本地 TDD](../../../domains/frontend/skills/test-driven-development/SKILL.md) 的綠燈後可選重構，禁止刪除既有工作，Review 保持唯讀。 |
| [Spec Kit 任務模板](https://github.com/github/spec-kit/blob/main/templates/tasks-template.md)、[implement-spec](https://github.com/mattpocock/skills/blob/main/skills/engineering/implement-spec/SKILL.md)、[Superpowers 子代理實作](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md) | 已有依賴圖、隔離工作樹、驗收歸屬及序列整合。保留一個 Task 內逐行為驗證，不另建測試 DAG、不綁定 issue tracker，也不恢復強制分支審查。 |
| [Trail of Bits property-based-testing](https://github.com/trailofbits/skills/blob/master/plugins/property-based-testing/skills/property-based-testing/SKILL.md) | 只在有明確不變量且專案已支援時採用，例如合法篩選條件的序列化與還原。一般畫面不額外引入 fast-check。 |
| [Anthropic webapp-testing](https://github.com/anthropics/skills/blob/main/skills/webapp-testing/SKILL.md)、[Microsoft Playwright CLI](https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md)、[GitHub Copilot Playwright 測試生成](https://github.com/github/awesome-copilot/blob/main/skills/playwright-generate-test/SKILL.md) | 分別提供檢視運行中頁面、瀏覽器操作、走過情境後產生測試。現有 Worker 不得操作瀏覽器。需要焦點、路由或真實布局證據時，優先使用專案既有且獲授權的測試腳本，採用[可重試斷言](https://playwright.dev/docs/test-assertions)。從現況錄出的測試仍要與獨立需求比對。 |

### 本機反例實驗

用暫存 `query.mjs` 和現有 [Source.test](../../../workflows/implementation/engine/implementation_source.py#L255) 重現 [Source 文件](../../../workflows/implementation/docs/implementation-v2/SOURCE.zh-TW.md) 中 syntax 與 contains 的檢查形式。檔案內容為 `export const first = get => get('/orders')({page:1});`，第二次只將頁碼改為 2。使用 Node 的獨立斷言觀察呼叫端送出的路徑與頁碼。

| 受測版本 | 語法 | 含有指定查詢字串 | 斷言收到 /orders 與第一頁 |
|---|---|---|---|
| 正常頁碼 1 | 通過 | 通過 | 通過 |
| 錯誤頁碼 2 | 通過 | 通過 | 失敗，ERR_ASSERTION |

這只驗證兩種靜態檢查的限制，沒有執行整套 Workflow，也沒有測量模型能否攔下錯誤。現有 [Plan 驗證](../../../workflows/implementation/engine/implementation.py#L115) 會核對驗收 ID 與檢查歸屬。建議在報告中由 runner 類型與結果推導證據，只有靜態檢查時明列「行為未驗證」。package 成功也須能指向實際行為案例。

### 建議先做的最小試點

1. 只選一個有既有測試環境、能穩定重現的 API 回歸問題。由同一個 Implementer 先交付測試變更，Python 限制寫入路徑。使用核准的產品規則或契約作預期值。
2. Python 在原實作上執行指定案例。只有預期斷言失敗才算 Red。測試未被發現、依賴缺漏、語法錯誤或逾時均不算。已通過時先釐清是否已修復。
3. 保留測試檔、fixture、runner 設定的摘要，實作階段只允許修改核准的產品程式碼。Green 需同一案例通過。若更正測試，重新取得 Red 證據。重構按需進行，重跑同一案例與整合檢查。
4. 沿用現有 Verifier 核對行為及測試來源，不增加 Test Writer。修正與測試留在同一 worktree，不將刻意失敗的中間版本送進整合佇列。

**尚需 Engine 支援。** [Worker](../../../workflows/implementation/engine/implementation_workers.py#L115) 現在一次交付所有寫入檔，[package runner](../../../workflows/implementation/engine/implementation_source.py#L248) 只保留退出結果，無法判定失敗原因。試點需先支援分階段寫入與最小化的案例識別、失敗分類和摘要。不要把任意非零退出碼當作 Red，也不要把原始測試輸出直接轉送給模型。

## Review：精準觸發，不加派審查席次

| 實際讀取的來源 | 建議 |
|---|---|
| [Anthropic pr-test-analyzer](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/pr-review-toolkit/agents/pr-test-analyzer.md)、[silent-failure-hunter](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/pr-review-toolkit/agents/silent-failure-hunter.md) | 只採用兩個檢視角度。測試變更時，檢查錯誤分支是否也能通過。錯誤處理變更時，追查失敗是否被轉成正常空資料。沿用既有席次，不啟動 PR、額外 Agent 或全量掃描。 |
| [Matt Pocock code-review](https://github.com/mattpocock/skills/blob/main/skills/engineering/code-review/SKILL.md)、[Anthropic code-review 命令](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-review/commands/code-review.md) | 分開核對規格與專案慣例。已有候選問題驗證，不複製額外派工。缺少核准規格時不能推定違規。 |
| [Trail of Bits differential-review](https://github.com/trailofbits/skills/blob/master/plugins/differential-review/skills/differential-review/SKILL.md)、[Vercel web-design-guidelines](https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md) | 共用 client 或重要契約變更才追受影響呼叫者。UI 變更沿用已安裝規則。不得越過凍結快照查歷史或外部來源。 |

沿用[路由規則](../../../domains/frontend/overlays/staged-review-workflow/references/skill-routing.md)和[缺陷證據門檻](../../../workflows/review/skills/staged-review-workflow/references/finding-gate.md)。缺測試本身不列缺陷。若全域錯誤處理已攔截逾時並提示使用者，便不能只因局部 catch 回傳空陣列就判定靜默失敗。

## 怎麼決定是否保留改動

參考 [Anthropic skill-creator 對照評估](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md)。固定輸入、模型、推理強度、派工上限與 Git 基準，一次只改一項。以下是待做的對照，尚無品質提升數據。

| 流程 | 正例與反例 | 同時記錄的成本 |
|---|---|---|
| Design | API 已說明空狀態時不重問，逾時規則缺失時問對問題 | 追問輪數、MCP 次數 |
| Implementation | 錯頁須失敗，正頁須通過，環境錯誤不得被認為 Red。純樣式變更不啟動 API 測試循環 | Worker 次數、時間、修復次數 |
| Review | 能辨識被弱化的斷言與真正吞錯，也能排除已由全域處理的對照組 | 誤報、漏報、額外席次、Token |

若既有流程已得到相同結果，保留原流程。若只有特定類別改善，僅在該類別啟用。先評估單一 Task 的證據，再決定是否值得調整角色數量。
