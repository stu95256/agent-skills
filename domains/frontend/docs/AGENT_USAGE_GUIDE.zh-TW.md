# 前端 Agent 中文使用指南

本文件說明何時選擇 user-facing Custom Agent、應附加哪些 Markdown，以及建議的輸入格式。Plugin 安裝方式請參考 [`VS_CODE_CHAT_SETUP.zh-TW.md`](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md)。

Staged、Branch Review 與 Frontend Implementation 共用獨立 Copilot CLI（Ubuntu）與 Python 控制器派工。僅 VS Code Skill Creator 仍使用 VS Code Local，請先確認該環境可用。詳見[相容性核對](../../../workflows/review/skills/staged-review-workflow/references/vscode-copilot-compatibility.md)。

## 使用原則

請優先選用以下四個工作入口。

| Agent | 適用情境 | 最重要的輸入 |
|---|---|---|
| [Frontend Design](../../../workflows/design/docs/FRONTEND_DESIGN.zh-TW.md) | VS Code Chat 或 CLI 討論設計、釐清缺口 | 畫面目標、Figma 節點、可查詢的 MCP 與範圍 |
| Frontend Implementation | 在 Ubuntu／Copilot CLI 依核准計畫產生隔離補丁與分支審查 | 結構化 `plan.json`、同版核准 `design.json`、外部 `policy.json` |
| Frontend Review | staged 或 branch review | 明確 review mode 與 Git scope |
| VS Code Skill Creator | 建立或改善 Agent Skill | Skill 目標、正負觸發例、目的位置 |

Review 與 Implementation 均透過獨立 Copilot CLI 與套件內 Python 程式在受控目錄派工，不使用 `agent/runSubagent` 或直接修改受審／目標工作目錄。僅技能建立流程（`VS Code Skill Creator`）使用 Local 的 `agent/runSubagent`，傳入精確的 `agentName`、完整 `prompt` 和 `description`。獨立的 Staged 與 Branch Review 遵守凍結證據、覆蓋及驗證規則。詳見[角色分工](AGENTS.md)。

設計流程不會自動派工。需要獨立查證時，請向 **Frontend Design** 提出要求，確認證據範圍與 BYOK 端點後，由 `design_dispatch.py` 啟動 **Frontend Design Validator**。操作見[驗證指南](../../../workflows/design/docs/FRONTEND_DESIGN.zh-TW.md#選用獨立查核)。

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

實作流程統一在 Ubuntu 與獨立 Copilot CLI 下執行隔離控制器。詳細命令與欄位請參考 [獨立部署指南](../../../workflows/implementation/skills/incremental-implementation/references/implementation.md) 與 [source 操作指南](../../../workflows/implementation/docs/implementation/SOURCE.zh-TW.md)。此入口只從目標 Git 提交投影授權檔案到暫存隔離倉庫，保留原倉庫的分支與未提交變更。

要在原始碼倉庫測試獨立 Copilot CLI 的三角色派工，請使用 [M4 隔離實驗](../../../workflows/implementation/docs/implementation/CLI.zh-TW.md)，可在暫存倉庫執行單一按鈕或四任務訂單頁。

實作止於本機隔離補丁（`changes.patch`）與實作驗證紀錄。可另用 `reviewHandoff` 啟動獨立審查。PR 標題、描述、建立與更新由另外的流程負責，不列入實作驗收，也不自動觸發。

### 啟動與執行（Ubuntu Bash）

將完整的 `plugins/frontend` 部署到目標專案外的可信目錄，確認 Git、Python 3.10+、`uv`（或已安裝 `jsonschema==4.26.0` 的 `python3`）及獨立 Copilot CLI 與 BYOK 設定（`~/.copilot/providers.json`，權限 `600`）皆已就緒：

```bash
PLUGIN_DIR="/opt/agent-skills/plugins/frontend"
controller="$PLUGIN_DIR/skills/incremental-implementation/scripts/implementation.py"

# 1. 查看與挑選三個角色（implementer / verifier / reviewer）的 BYOK 模型與 effort
uv run "$controller" runtime --models
uv run "$controller" runtime --pick

# 2. 啟動 CLI 協調器（或直接以 uv run "$controller" 執行下方步驟）
copilot --plugin-dir "$PLUGIN_DIR" --agent frontend-implementation
```

### 必要輸入

- 目標 Git 儲存庫根目錄（`--repo`，須指向已提交的 `baseSha`）
- 已核准的 [Design Handoff JSON](../../../workflows/design/skills/frontend-design-workflow/references/handoff.md)（`--design`，`status` 為 `approved`）
- 通過獨立審查且符合 [Schema](../../../workflows/implementation/docs/implementation/protocol.schema.json) 的結構化計畫（`plan.json`）
- 存放於目標倉庫外的授權檔（`--policy`），綁定 `planHash`、`designDigest`、`reads`、`scope`、`checks`、`runners`、各角色 BYOK `models`／`efforts`

### 標準操作流程

以下示範手動終端機。Chat 會先展示上次設定並詢問是否修改。自動化可用 `--unattended` 或指定外部 `--settings FILE`。詳見[派工設定](../../../workflows/implementation/skills/incremental-implementation/references/implementation.md)。

```bash
inputs=("$plan" --repo "$repo" --design "$design" --policy "$policy")
uv run "$controller" doctor --repo "$repo"
uv run "$controller" source-check "${inputs[@]}"
# 確認 status 為 source_preflight 且授權無誤後再執行
uv run "$controller" source "${inputs[@]}" --interactive
# 中斷時以原始輸入與輸出的 root 接續：uv run "$controller" source-resume "${inputs[@]}" --root "$root"

uv run "$controller" git-status --root "$root"
git -C "$repo" apply --check "$patch"
```

只有 `deliveryStatus` 為 `ready` 且唯讀 `git apply --check` 通過，補丁才視為可交付；控制器不會自動套用補丁、commit 或 push。

---

## Frontend Review

請在最上層選擇 `Frontend Review`，明確指定 Staged 或 Branch。從 VS Code Chat 的終端機、Ubuntu 或 Multica 使用同一份完整套件。依[安裝指南](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md) 設定 `REVIEW_PLUGIN_DIR` 為可信任的 `plugins/frontend` 絕對路徑。互動審查先顯示上次設定，再詢問是否逐項修改。無人值守時先設定 `REVIEW_MODEL` 與 `REVIEW_VALIDATOR_MODEL`。

```bash
dispatcher="$REVIEW_PLUGIN_DIR/skills/staged-review-workflow/scripts/review_dispatch.py"
python3 "$dispatcher" doctor --plugin-dir "$REVIEW_PLUGIN_DIR"
```

完成環境核對後，可啟動實際會消耗額度的審查會話。

```bash
copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent frontend-review
```

請在輸入中附上受審儲存庫的絕對路徑。Branch 預設目前分支對 `master`，在 Multica 應明確給定 source，避免誤審任務分支。Staged 需核對 checkout 身分。若要檢查開發者原本的 index，請在同一台主機使用原 checkout 的 `in_place` 模式。

### 選擇審查強度

預設使用 Deep。指定 `light` 或 `輕量` 可使用輕量模式。兩種 Git 範圍都支援以下三種強度。

| 強度 | 每個技能與範圍的審查人數 | 獨立驗證 | 請求範例 |
|---|---|---|---|
| Deep（預設） | 至少兩人，各自獨立 | 所有候選問題及全部覆蓋範圍 | `staged review` |
| 輕量（Light） | 至少一人 | 每項候選問題，高風險與拆分重派範圍另驗覆蓋 | `light branch review topic into master` |
| Quick | 由目前的 agent 直接檢查 | 自行反證，無正式核准 | `Quick staged review` |

Quick 直接檢查快照及重驗，註明未經獨立驗證。Deep 與輕量模式使用 Python 依計畫派工，每項工作使用獨立的 Copilot CLI 會話。無法派工時回報 `Incomplete`。舊版未指定強度的執行計畫沿用 Deep 門檻。

Staged 只讀固定的 index 變更，發布前重查 HEAD 及 index。Branch 從固定的 merge base 審到 source，排除所有未提交內容。詳見[審查契約](../../../workflows/review/skills/staged-review-workflow/references/review-contract.md)。

兩種 mode 共用逐項證據門檻：SKILL checklist 只產生待查候選，不會因為有 assertion、大檔案、重複分支或缺少測試就直接認定有 bug。每個 finding 都要指出預期契約、可達觸發條件、錯誤結果及本次變更造成的前後差異，並檢查呼叫端、上游驗證、guard 與套件版本是否已排除該情境。Validator 會逐項回報 confirmed／rejected／unresolved；所有必要 pass 都確認的問題才會進入最終報告。缺少關鍵證據或仍有爭議時標示 Incomplete；完整檢查後零 findings 是有效結果。具體可達的條件式 bug 仍保留，靜態證據充分時不要求一定執行測試。參考來源與後續誤報評估案例見[review precision references](../../../workflows/review/skills/staged-review-workflow/references/review-precision.md)。

具體新增的重複 helper／key 或已建立的 repo 慣例違規，可附上既有實作、語意適用性及引入位置，列為 Low／nit（非阻擋），不必虛構 runtime bug。個人風格偏好仍不列入。涉及第三方套件行為時，必須讀取與固定 lockfile 套件實例、patch、export 條件一致的實作原始碼，不能只靠最新版文件或記憶。

重試不增加獨立審查人數。輕量模式若只有一般風險，且沒有重派、拆分或候選問題，會直接由本機程式執行最後檢查與產生報告。派工與重試設定見[批次派工協定](../../../workflows/review/skills/staged-review-workflow/references/batch-dispatch.md)。

Deep 與輕量模式支援選用的 Azure description worker：由 coordinator 透過已啟用的 Azure DevOps MCP 唯讀擷取可辨識的 PR、相關 work item description，再交給 worker 與固定程式碼比對。可在請求中提供 PR／work item 連結或 ID；不需為此開啟 MCP。MCP 未啟用、找不到唯一 PR 或重試後仍失敗時揭露跳過，不會因此讓已完成的 code review 變成 Incomplete。Staged 與遠端 PR 提交不同時只做部分比對，description 觀察與 code findings 分開呈現。自訂 MCP server 名稱需在 coordinator 的工具選擇啟用實際 namespace。

### 升級後的 SKILL 選用

基礎審查固定使用 `code-review-and-quality`；其他 SKILL 需要實際變更與具體風險，不會因為有 TSX 檔案就全部啟用。重疊規則若已被選定 SKILL 涵蓋，會記錄原因並避免重複派工。

| 變更證據 | 使用 SKILL | 新版審查重點 |
|---|---|---|
| TanStack Query／React Query hook、key factory、mutation 或 cache 操作，含專案 wrapper | [query-cache-review](../overlays/staged-review-workflow/references/query-cache-review.md) | key 與輸入一致性、失效／refetch 範圍、mutation 等待與順序、取消／樂觀更新回復、cache 一致性及 lockfile 對應實作 |
| OpenAPI schema、產生的型別或工具設定變更 | [openapi-typescript](../skills/openapi-typescript/SKILL.md) | 比對 schema、實際宣告與呼叫端，不重新產生檔案 |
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
請建立一個名為 `<skill-name>` 的 Agent Skill，目標是 Repository 的 `domains/frontend/skills/<skill-name>/`，再用 `python scripts/build.py --plugin frontend` 打包進 plugin。
用途：<用途>。
先定義正向與負向觸發 query，完成 validation 與 holdout evaluation 後再回報最佳 description。
```

### 完整輸入模板

```markdown
請執行 VS Code Skill Creator。

## Skill identity
- Name：`<lowercase-kebab-case>`
- Target：`domains/frontend/skills/<skill-name>/`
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
