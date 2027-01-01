# 從核准 Plan 產生原始碼補丁

在 agent-skills 原始碼根目錄操作。VS Code Chat 和 Copilot CLI 可共用 [source 提示檔](../../../../.github/prompts/frontend-implementation-source.prompt.md)。需要 Git 支援 merge-tree --write-tree、uv、Python 3.10+。本機 JS 語法檢查需要 Node.js，TS 另需支援 stripTypeScriptTypes。建議使用已驗證的 Node.js 22.23.2。

## 交付範圍

在獨立部署環境啟動 `copilot --plugin-dir "$PLUGIN_DIR" --agent frontend-implementation`，或在本原始碼倉庫選擇 [frontend-implementation-v2](../../../../.github/agents/frontend-implementation-v2.agent.md)（`copilot --agent=frontend-implementation-v2`）。兩端共用同一套 V2 控制器，舊版 V1 VS Code Local 子代理直接改檔模式已移除。

source-check 只檢查設計、Plan、路徑、授權與檢查器。source 另啟動獨立 Copilot CLI。每次嘗試最多使用三個 session，最終再使用一個 reviewer session。模型服務可能計費。不要把憑證、機密或未授權外傳的內容放入設計、Plan 或選定的檔案。控制器會將設計決策、排除項、API 契約、需求、相關原始碼與前次修復內容交給指定模型。最終 reviewer 會收到全部核准的原始碼快照與變更。檔名檢查無法辨識所有敏感資料。

引擎從目標 Git 提交複製明列的文字檔，在本機暫存倉庫建立任務分支、worktree 與 integration。sourceBase 是原專案提交，settings.initial 是複製後的起點，兩者 SHA 不同。原專案不增加分支、commit 或 worktree，也不執行安裝、推送或 PR。通過時交付暫存目錄下的 changes.patch。它只包含核准路徑的差異，沒有自動套用。原專案的未提交修改不會納入快照，可能影響後續套用。

## 輸入與審核

先完成 [設計與計畫核對](CLI.zh-TW.md)。由可信任的控制端確認設計已核准、Plan 經獨立審查、模型與資料範圍可以使用，並在目標倉庫外建立 policy。欄位為控制端聲明，不驗證簽署者身分。不要讓實作者自己簽發授權。下面是同一 Task 更新查詢並新增空狀態文案的範例。請替換路徑、摘要和模型 ID。

```json
{
  "repo": "D:\\projects\\shop",
  "planHash": "<Plan 檔案 SHA-256>",
  "designDigest": "<design 檔案 SHA-256>",
  "approval": "isolated-source",
  "planReviewed": true,
  "maxRepairs": 1,
  "models": {
    "implementer": "<primary>",
    "verifier": "<primary>",
    "reviewer": "<review>"
  },
  "efforts": {"implementer": "default", "verifier": "default", "reviewer": "default"},
  "scope": ["src/orders/query.ts", "src/orders/empty.js"],
  "reads": ["src/orders/query.ts", "src/orders/empty.js", "src/orders/client.ts"],
  "checks": ["AC1", "client", "empty"],
  "runners": {
    "AC1": {"kind": "syntax", "path": "src/orders/query.ts"},
    "client": {"kind": "contains", "path": "src/orders/query.ts", "text": "get('/orders')"},
    "empty": {"kind": "syntax", "path": "src/orders/empty.js"}
  }
}
```

- Plan 的 scope 必須等於所有 writes 的聯集。policy.reads 要涵蓋讀寫檔案。Task 的 reads 應明列既有 API client、相鄰元件、測試或專案規範，Worker 另外會取得自己負責檔案的原始內容。每項 writes 必須全部有實際變更。支援新增與替換，未開放刪除、重新命名、權限變更或任意命令。
- 實作檔支援 js、mjs、ts、jsx、tsx、vue、css、scss、html。唯讀檔另可使用 md、json、graphql、yaml、yml。只接受一般非執行檔，UTF-8，最多 100 個路徑，每檔 128 KiB，Plan、設計及初始檔案序列化合計 384 KiB 以內。保留 final 作為最終審查 ID。
- 每個 Task 的 checks 和 finalChecks 都要涵蓋其寫入檔案。syntax 對 JS、MJS 執行 Node ESM 語法檢查，對可移除型別的 TS 先去除型別。contains 只比對文字。這兩項無法證明型別、執行期、瀏覽器行為或 API 真的通過。需要行為驗證時登記下方的 package 檢查。
- 若設計要求沿用既有 API 封裝，將實際呼叫者和封裝放入 reads，在 apiIntegrations 記錄契約、對應及錯誤處理方式，並在 checks 設定可重現的測試。控制器不會自行發出業務 API 請求。

## 執行

參閱[互動設定、可選 Policy 欄位及 nextAction](../../skills/incremental-implementation/references/implementation-v2.md#互動設定與無人值守)。Chat 先使用 `source-check --preferences`，確認後將選擇物件單獨存至外部 JSON，執行 `source-check --settings FILE` 及 `source --settings FILE --remember`。自動化可使用 `--unattended`，不會讀寫互動偏好。以下示範人員操作的終端機。

`doctor --repo REPO` 從提交盤點根目錄的套件管理器、鎖檔、測試和建置腳本、可能的 API 入口。source-check 只分析明列檔案，額外提供呼叫名稱。這些提示不能推定已遵循 API 契約。套件管理器可從明確的 packageManager 或唯一鎖檔推導。宣告與鎖檔衝突時 package 檢查會停止。請在 tasks.reads 和 policy.reads 中明列必要的鎖檔與 package.json。模型 ID 可省略，預設直接讀取 policy.models。三個角色均須使用本機 BYOK 清單中的完整 provider/id。可用 `runtime --pick` 取得候選設定。policy.efforts 可逐角色設定，缺少時使用 default。復原時須維持原始 policy。

```powershell
$inputs = @('./plan.json', '--repo', 'D:/projects/shop', '--design', './design.json', '--policy', 'D:/control/shop-policy.json')
uv run scripts/implementation.py source-check @inputs
# 確認 status 為 source_preflight，再依 runtime --models 回傳的 ID 選擇
$cli = Read-Host '獨立 Copilot CLI 絕對路徑'
$run = uv run scripts/implementation.py source @inputs --cli "$cli" --interactive | ConvertFrom-Json
$run.queue | Format-Table task,attempt,phase,evidence
$run.projectChecks | ConvertTo-Json -Depth 8
if ($run.status -eq 'completed') {
    uv run scripts/implementation.py git-status --root "$($run.root)"
    git -C D:/projects/shop apply --check "$($run.patch)"
}
```

### 中斷恢復

原控制器已退出後執行。先確認 root 是自己建立的可信目錄。

```powershell
uv run scripts/implementation.py git-status --root "$($run.root)"
uv run scripts/implementation.py source-resume @inputs --cli "$cli" --root "$($run.root)"
```

Ctrl+C 會要求程序停止，可能需等當前檢查返回。復原沿用原槽數、修復上限與失敗次數，核對原始提交、Plan、policy、提供者及候選版本。已記錄推進意圖時比對整合分支，避免重建已推進的提交。中斷的未完成 Task 使用新工作樹，可能產生額外模型費用。若 active-* 記號仍在，程序結束狀態未確認，保留隔離目錄停止執行。已失敗的終態不自動重開。

### 補丁交付與獨立審查

`status=completed` 且 `deliveryStatus=ready` 表示實作檢查通過並已匯出補丁。交付前仍須對目標工作目錄做唯讀檢查。若檢查失敗，請回報衝突並保留補丁。

```powershell
$state = uv run scripts/implementation.py git-status --root "$($run.root)" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $state.deliveryStatus -ne 'ready') { throw '補丁尚未就緒' }
git -C D:/projects/shop apply --check "$($state.patch)"
if ($LASTEXITCODE -ne 0) { throw '補丁無法套用' }
$state.reviewHandoff
```

如需獨立 Branch Review，將 `reviewHandoff.repo` 當作審查倉庫，比對 `target`（隔離基準）到 `source`（integrationHead）。這兩個 SHA 屬於隔離倉庫，只有授權投影的檔案可供查閱。審查前保留本機 root。Review 自行擷取快照並選擇派工設定，`ready` 不代表審查核准。

舊版 `source-review`、`source-accept` 已移除。新政策省略 `branchScopes`。恢復舊工作時須保留原政策以符合雜湊，該欄位不會觸發派工。

--slots 可用 1 到 3，--repairs 可用 0 到 3 且不得超過 policy.maxRepairs。--verifier-model 可另選驗收模型。角色 ID 必須同時符合授權和實際模型清單。認證方式見 [CLI 指南](CLI.zh-TW.md)。不會靜默切換到模擬。source 的 executionEnabled=true 只涵蓋隔離副本。

控制器在 Task 和 candidate SHA 都執行檢查。最後在整合版本跑 finalChecks，另啟動獨立 reviewer。通過才核對原 HEAD 和總變更範圍，於隔離基準檢查補丁可套用並記錄 patchSha256。git-status 會核對補丁與整合分支。測試失敗可在上限內重派，越界、缺少權限或未取得唯一回報會停止該 Task。保留失敗現場。不要用模擬的 git-resume 接管。

## 驗收分級與 TDD

[設定方式及完整範例](../../skills/incremental-implementation/references/implementation-v2.md#驗收證據與回歸測試)。`source-check` 的 `acceptanceChecks` 僅宣告預計使用的證據種類。舊版 `syntax` 與 `contains` 對應 static，`package` 對應 package。兩類都不會直接標記為已驗證行為。TDD 需要 Red 及三階段 Green。另可依[每個 Task 的測試策略](../../skills/incremental-implementation/references/implementation-v2.md#每個-task-的測試策略)選用 browser、visual 或 property，三階段實測均符合預期後才列入 `behaviorVerified`。上方 AC1 範例只做語法檢查，不能證明查詢頁碼正確。

## 專案套件測試

需要本機 Docker Linux 容器及已在本機的可信映像。將 package.json、測試與必要設定、原始碼列入 Task reads 或 writes。package.json 需宣告 scripts 並可辨識套件管理器，支援 npm、pnpm、yarn、bun。以下範例可作為 runners 的一個檢查。將同名 ID 登記到 checks 及對應 Task 或 finalChecks。

```json
{
  "orders-test": {
    "kind": "package",
    "image": "company/frontend-checks@sha256:<64 位小寫十六進位摘要>",
    "script": "test:orders"
  }
}
```

映像需預備套件管理器、依賴和離線測試環境。工作目錄 /source 只讀，只有納入快照的檔案，沒有 .git 或主機 node_modules。請將依賴放在映像能解析的路徑，例如 /node_modules，快取與輸出寫入 /tmp。Docker 使用本機端點、停用網路與自動拉取，限時 120 秒。容器無法啟動或測試失敗不會改用文字比對。這條執行路徑仍待有 Docker 的環境驗證。
