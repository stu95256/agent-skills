# VS Code Chat Custom Agents 中文使用指南

本文件說明何時選擇 user-facing Custom Agent、應附加哪些 Markdown，以及建議的輸入格式。Plugin 安裝方式請參考 [`VS_CODE_CHAT_SETUP.zh-TW.md`](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md)。

本套件的 agent 使用 `target: vscode`，設定適用於 **VS Code Local harness**。請先確認 Chat session 選的是 Local；`target` 不會替你切換執行環境。新版原生 Copilot harness 使用 `task`，也不直接支援 Local 的 `agents` allowlist，不能只換工具名稱就視為相容。官方來源與差異見[相容性核對](../../../shared/skills/staged-review-workflow/references/vscode-copilot-compatibility.md)。

## 使用原則

本 catalog 只有以下三個 user-facing Agents：

| Agent | 適用情境 | 最重要的輸入 |
|---|---|---|
| Frontend Implementation | 執行已核准的計畫 | 已核准計畫、驗收條件、允許修改範圍 |
| Frontend Review | staged 或 branch review | 明確 review mode 與 Git scope |
| VS Code Skill Creator | 建立或改善 Agent Skill | Skill 目標、正負觸發例、目的位置 |

`Frontend Implementer`、`Frontend Reviewer` 等 worker 設定為 `user-invocable: false`。不要在 Agent picker 直接尋找或選擇它們；coordinator 會透過 `agent/runSubagent` 呼叫。

Local 呼叫必須把 worker 的實際名稱放在 `agentName`、完整任務放進 `prompt`，並提供 `description`。省略 `agentName` 會繼承目前 agent 的設定，不能當成嚴格 review 的匿名 reviewer 備援。Validator 需要的證據摘錄也必須明確傳入；父 agent 不會自動收到 worker 所有中間工具輸出。JSON、token 目標與重試額度是本套件的提示協定，不是 VS Code 原生強制保證。

## 如何提供 Markdown

推薦把本次任務資料寫成獨立 Markdown，例如：

```text
docs/tasks/TASK-123.md
```

然後在 VS Code Chat：

1. 選擇適合的 Custom Agent。
2. 使用 Chat 的附件／Add Context 功能加入該 Markdown，或在訊息中提供清楚的 workspace-relative path。
3. 貼上本文件對應的輸入模板。

只需要附加本次任務、計畫或錯誤證據。不要重複附加 `skills/**/SKILL.md` 或 workflow reference；Agent 會從已安裝的 catalog 載入它們。

不要在 Markdown 中放 API key、token、cookie、password、private key 或 connection string。

## 共用輸入欄位

複雜任務建議包含：

```markdown
# Goal
<!-- 要完成什麼，以及使用者可觀察到的結果 -->

# Context
<!-- 相關頁面、component、route、API、設計或 issue -->

# Relevant paths
<!-- workspace-relative paths；未知可寫「請先調查」 -->

# Current behavior
<!-- 現在發生什麼 -->

# Expected behavior
<!-- 應該發生什麼 -->

# Constraints
<!-- 不可改的 API、相容性、套件、設計、時程或安全限制 -->

# Acceptance criteria
- [ ] 可驗證條件 1
- [ ] 可驗證條件 2

# Verification
<!-- 期望執行的 test、lint、typecheck、build -->

# Output
<!-- 希望得到計畫、實作、finding report 或 Skill package -->
```

缺少的 Repository 事實可以要求 Agent 先調查；不要為了填滿模板而猜測。

---

## Frontend Implementation

### 何時使用

已經有明確且核准的 implementation plan，需要依序實作、驗證與 review 時使用。需求與可執行計畫應先補齊，再交由此 Agent 實作。

### 建議附件

- 已核准計畫，例如 `docs/plans/TASK-123-plan.md`
- 原始需求或 acceptance criteria
- 前次 review findings（若是修正回合）

### 最小輸入

```text
請實作附件 TASK-123-plan.md 中已核准的計畫。
只修改計畫允許的範圍，執行其中的驗證，完成後回報實際修改、命令結果與剩餘風險。
不要 commit 或 push。
```

### 完整輸入模板

```markdown
請執行 Frontend Implementation。

## Approved plan
- 附件：`docs/plans/TASK-123-plan.md`
- 計畫狀態：已核准

## Allowed changes
- `src/...`
- `tests/...`

## Forbidden changes
- 不修改：`...`
- 不新增 dependency／不改 API contract／其他限制

## Acceptance criteria
- [ ] ...
- [ ] ...

## Required verification
- `npm run lint`
- `npm run typecheck`
- `npm test -- ...`

## Git authorization
- 允許修改檔案：是
- 允許 commit：否
- 允許 push：否
```

若需要 commit 或 push，必須在輸入中另外明確授權。

---

## Frontend Review

使用時必須明確指定一種 mode。

請在最上層 Agent picker 選擇 `Frontend Review`，或由目前最上層 agent 直接使用 review Skill；不要先把 coordinator 派成 subagent，再要求它派 reviewer。這套流程不需要開啟巢狀委派。

### 這次 SKILL 升級後的流程

兩種 mode 共用[審查契約](../../../shared/skills/staged-review-workflow/references/review-contract.md)，各自保留 Git 範圍與 reviewer 數量。Agent 會自行讀取契約，使用者不需要額外附加。先安裝 [Frontend Review Dispatcher Extension](../../../extensions/review-dispatcher/README.md)。檢查模型只需設定在 [Frontend Reviewer](../../../shared/agents/domain/reviewer.agent.md) 與 [Frontend Security Reviewer](../../../shared/agents/domain/security-reviewer.agent.md) 的 `model` 欄位；Extension 不傳入模型覆寫，交由 VS Code 套用具名 agent 設定，skill 不重複指定。驗證階段沿用原本的 stage plan／Extension 模型設定。Main agent 每個階段只呼叫一次批次工具，由 Extension 程式直接派出具名 worker；不再由 main agent 大量逐個派工。

```mermaid
flowchart TD
    A[指定 mode 與 Git 範圍] --> B[固定快照與相依設定]
    B --> C[依變更證據選 SKILL 與風險]
    C --> D[建立每個檔案及 hunk 的覆蓋表]
    D --> E[Extension 一次啟動所有就緒 reviewer]
    E --> F[核對 schema、快照與實際覆蓋]
    F --> G[合併 finding 並判定影響]
    G --> H[Validator 檢查覆蓋及結論]
    H --> I{必要門檻完整?}
    I -->|是| J[回報快照、結論與 findings]
    I -->|否| K[Incomplete 並保留已確認 findings]
```

| 項目 | Staged | Branch |
|---|---|---|
| 審查內容 | 固定的 cached diff 與 index blobs | 固定 merge-base → source 的 committed diff |
| 每個選定 SKILL／風險範圍 | 至少兩個獨立完成的 reviewer | 至少兩個獨立完成的 reviewer |
| Aggregation validator | 一次有效 pass | 一次有效 pass |
| 審查中版本改變 | HEAD／index 改變則 Incomplete，另開新回合 | 繼續審查已固定 SHA，明確回報版本 |

人數與覆蓋必須同時達標。例如 A 只看表單、B 只看翻譯，不代表兩個檔案都被審查兩次。大型 diff 會分組，每組仍須達到該 mode 的獨立審查門檻。重試取代舊 attempt；看過其他 reviewer 結論的仲裁 pass 不補入獨立人數。

兩種 mode 共用逐項證據門檻：SKILL checklist 只產生待查候選，不會因為有 assertion、大檔案、重複分支或缺少測試就直接認定有 bug。每個 finding 都要指出預期契約、可達觸發條件、錯誤結果及本次變更造成的前後差異，並檢查呼叫端、上游驗證、guard 與套件版本是否已排除該情境。Validator 會逐項回報 confirmed／rejected／unresolved；所有必要 pass 都確認的問題才會進入最終報告。缺少關鍵證據或仍有爭議時標示 Incomplete；完整檢查後零 findings 是有效結果。具體可達的條件式 bug 仍保留，靜態證據充分時不要求一定執行測試。參考來源與後續誤報評估案例見[review precision references](../../../shared/skills/staged-review-workflow/references/review-precision.md)。

具體新增的重複 helper／key 或已建立的 repo 慣例違規，可附上既有實作、語意適用性及引入位置，列為 Low／nit（非阻擋），不必虛構 runtime bug。個人風格偏好仍不列入。涉及第三方套件行為時，必須讀取與固定 lockfile 套件實例、patch、export 條件一致的實作原始碼，不能只靠最新版文件或記憶。

預設一次派出該階段所有就緒任務，可另設併發上限。呼叫失敗、隨機中斷、空結果或無法解析的回覆，由 Extension 等待 60 秒後重試，每個任務總共最多 5 次（包含第一次）。每次執行上限預設 15 分鐘，可調整；超時先取消並等待呼叫結束，未確認結束時中斷階段，不重複派工。成功任務不重跑，重試不增加 reviewer 人數。缺證或 validator 語意否決則在階段結束後交由 main agent 補正，不盲目原樣重試。

每次嘗試的完整輸出／錯誤會立即分檔寫入 repository 外的 evidence store。全階段任務回傳或達失敗上限後，工具只回傳 manifest 位置、雜湊與階段狀態；main agent 先讀索引，再分批讀取所有任務結果，包含失敗項目。主要審查、coverage／claims 驗證、最終 manifest 各有階段邊界；不把大量輸出合併傳回 Chat。必要席次或驗證缺失仍為 `Incomplete`，保留已確認 findings。詳細規則見[批次派工協定](../../../shared/skills/staged-review-workflow/references/batch-dispatch.md)與[執行與證據傳輸契約](../../../shared/skills/staged-review-workflow/references/runtime-and-evidence.md)。

另有一個可容許失敗的 Azure description worker：由 coordinator 透過已啟用的 Azure DevOps MCP 唯讀擷取可辨識的 PR、相關 work item description，再交給 worker 與固定程式碼比對。可在請求中提供 PR／work item 連結或 ID；不需為此開啟 MCP。MCP 未啟用、找不到唯一 PR 或重試後仍失敗時揭露跳過，不會因此讓已完成的 code review 變成 Incomplete。Staged 與遠端 PR 提交不同時只做部分比對，description 觀察與 code findings 分開呈現。自訂 MCP server 名稱需在 coordinator 的工具選擇啟用實際 namespace。

### 升級後的 SKILL 選用

基礎審查固定使用 `code-review-and-quality`；其他 SKILL 需要實際變更與具體風險，不會因為有 TSX 檔案就全部啟用。重疊規則若已被選定 SKILL 涵蓋，會記錄原因並避免重複派工。

| 變更證據 | 使用 SKILL | 新版審查重點 |
|---|---|---|
| TanStack Query／React Query hook、key factory、mutation 或 cache 操作，含專案 wrapper | [frontend-ui-engineering](../skills/frontend-ui-engineering/SKILL.md) | key 與輸入一致性、失效／refetch 範圍、mutation 等待與順序、取消／樂觀更新回復、cache 一致性及 lockfile 對應實作 |
| 表單的 values、reset、subscription、submit 或 Zod schema | [react-hook-form-zod](../skills/react-hook-form-zod/SKILL.md) | dirty 欄位與背景刷新、儲存／取消後的基準、切換資料身分、數字空值與 input/output 型別、非同步送出 |
| 翻譯 key、locale、格式或初始化 | [internationalization-i18n](../skills/internationalization-i18n/SKILL.md) | 保留現有框架及訊息格式，檢查 namespace、插值、複數、初始化與 server/client 邊界；CLI status 不代表譯文品質 |
| 頁面層級、密度、版型或明確設計 critique | [frontend-design](../skills/frontend-design/SKILL.md) | 依 Persuade／Operate／Read／Experience 判斷；尊重既有 token、內容與核准設計，不以個人美感要求重做 |
| 互動、文案、響應式行為 | [web-design-guidelines](../skills/web-design-guidelines/SKILL.md) | 針對實際變更及專案慣例，與設計 SKILL 有不同問題時才同時派工 |
| 已修改行為測試，或明確要求檢查 TDD 品質 | [test-driven-development](../skills/test-driven-development/SKILL.md) | 從公開介面觀察行為、獨立推導預期值，找出掩蓋錯誤的 assertion／mock；不要求一律新增測試或追求覆蓋率 |

SKILL 內的實作步驟在 review 中只作為判斷準則，不會觸發改檔、instrument、extract、安裝套件或寫入工作目錄的驗證。這次不加入已排除的瀏覽器測試、無障礙專項或動畫效能流程。沒有對應畫面證據時，不會宣稱已驗證實際視覺效果。

### Staged mode

只 review `git diff --cached`。未 staged、untracked 與 branch history 都不在範圍。

Agent 會固定 HEAD、index manifest 與 blob IDs；需要完整檔案時，讀取固定的 index blob，不把尚未 staged 的內容混入。最終結論附上審查快照識別。

```markdown
請使用 Frontend Review 的 staged mode。

## Scope
- 只檢查：`git diff --cached`
- 排除 unstaged／untracked：是

## Focus
- correctness
- maintainability
- 表單／翻譯／互動生命週期（有對應變更時）
- security/privacy（如適用）

## Output
回報審查快照、結論與具體 findings，附檔案與行號。
不要修改檔案，不要提出只有新增 unit test 的建議；已修改測試中的實際錯誤仍須審查。
```

### Branch mode

比較 source branch 相對 target branch 真正引入的 committed contribution。

```markdown
請使用 Frontend Review 的 branch mode。

## Git refs
- Source：`feature/example`
- Target：`master`
- 允許 non-destructive fetch target：是

## Scope
只 review pinned merge-base 到 pinned source SHA 的 committed diff。
排除 index、working tree、untracked files 與 target-only changes。

## Focus
- correctness
- regression risk
- architecture
- security/privacy（如適用）

## Output
回報 source、target、merge-base short SHA、verdict，以及具有檔案與行號的具體 findings。
```

Review Agent 永遠是 read-only；不要要求它順便修正。需要修正時，把 findings 交給 `Frontend Implementation`。

### 如何判讀結果及接續修正

- `Approve`：指定快照內沒有具體 findings，且範圍、覆蓋、人數與必要 validator 全部達標；不代表未執行的測試或視覺檢查已通過。
- `Request changes`：完成審查，存在具體且阻擋合併的 critical／high 問題。
- `Comment`：完成審查，存在其他具體問題。
- `Incomplete`：快照、上下文、覆蓋、人數或必要 validator 有缺口；仍列出已確認問題，不把「沒有發現」當作通過。
- `Degraded`：使用者明確接受未達完整標準的結果；必須揭露缺口，不能改標 `Approve`。

修正交接至少保留：審查快照／branch SHAs、finding、觸發條件、影響及預期行為。Implementation 依授權修正並執行相應驗證；之後以新快照重新 review，核對原問題及修正引入的影響，不沿用舊快照的通過結論。Review 本身不會自動開始修正或 commit。

---

## VS Code Skill Creator

### 何時使用

建立新的 Agent Skill、改善既有 Skill 的觸發描述，或用正負 query 評估 routing precision/recall 時使用。

### 建議附件

- 目標 Skill 的初稿或既有 `SKILL.md`
- 必須保留的 references／scripts／templates
- 正向與負向觸發範例

### 最小輸入

```text
請建立一個名為 `<skill-name>` 的 Agent Skill，目標是 Repository 的 `skills/<skill-name>/`（再用 `scripts/build_plugin.py` 打包進 plugin）。
用途：<用途>。
先定義正向與負向觸發 query，完成 validation 與 holdout evaluation 後再回報最佳 description。
```

### 完整輸入模板

```markdown
請執行 VS Code Skill Creator。

## Skill identity
- Name：`<lowercase-kebab-case>`
- Target：`skills/<skill-name>/`
- Purpose：...

## Must trigger for
- ...
- ...

## Must not trigger for
- ...
- ...

## Required resources
- references：...
- scripts：...
- templates：...

## Constraints
- 支援平台：Ubuntu／Windows／macOS
- 不允許：未確認的 CLI、load-time command、credentials
- Provenance／license：...

## Acceptance criteria
- frontmatter validation 通過
- relative resources 可解析
- training 與 holdout query 分離
- 回報 routing errors 與最佳 description
```

---

## 不需要選 Agent 的工作

下列工作直接使用 Agent Skill，比建立或選擇 Custom Agent 更合適：

### 產生 staged commit subject

```text
/staged-commit-message
```

建議輸入：

```text
/staged-commit-message
請只根據目前的 git diff --cached 產生至少五個英文 Conventional Commit subjects。
先簡短解釋 staged changes 的主要意圖、commit type 選擇、候選細節如何遞增，以及是否需要拆分 commit。
每個選項各占一行，從最簡短的安全描述依序增加到最詳細、但仍受 staged diff 支持的描述。
不要 stage、commit 或修改檔案。
```

其他單次、確定性、沒有特別工具邊界、handoff 或多 worker 編排的工作，也應優先使用 Skill，而不是新增 Agent picker 項目。
