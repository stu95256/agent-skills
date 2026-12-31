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
  "branchScopes": [
    {"skill": "code-review-and-quality", "paths": ["src/orders/query.ts", "src/orders/empty.js"], "context": ["src/orders/client.ts"]}
  ],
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

`doctor --repo REPO` 從提交盤點根目錄的套件管理器、鎖檔、測試和建置腳本、可能的 API 入口。source-check 只分析明列檔案，額外提供呼叫名稱。這些提示不能推定已遵循 API 契約。套件管理器可從明確的 packageManager 或唯一鎖檔推導。宣告與鎖檔衝突時 package 檢查會停止。請在 tasks.reads 和 policy.reads 中明列必要的鎖檔與 package.json。模型 ID 可省略，預設直接讀取 policy.models。三個角色均須使用本機 BYOK 清單中的完整 provider/id。可用 `runtime --pick` 取得候選設定。policy.efforts 可逐角色設定，缺少時使用 default。分支審查沿用 reviewer 與 verifier 的模型和強度，復原時須維持原始 policy。

```powershell
$inputs = @('./plan.json', '--repo', 'D:/projects/shop', '--design', './design.json', '--policy', 'D:/control/shop-policy.json')
uv run scripts/implementation.py source-check @inputs
# 確認 status 為 source_preflight，再依 runtime --models 回傳的 ID 選擇
$cli = Read-Host '獨立 Copilot CLI 絕對路徑'
uv run scripts/implementation.py runtime --cli "$cli" --models
$primary = Read-Host '實作及驗收模型 ID'
$review = Read-Host '審查模型 ID'
$run = uv run scripts/implementation.py source @inputs --cli "$cli" --model "$primary" --reviewer-model "$review" --slots 2 --repairs 1 | ConvertFrom-Json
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

### 最終分支審查

source 的 completed 表示已產出本機補丁，交付狀態仍為 awaiting_branch_review。控制器會對隔離倉庫的 settings.initial 和 integrationHead 擷取完整分支差異。只審查投影到該倉庫的程式碼，務必把必要的呼叫者與契約列入 reads。若要授權自動 Deep 審查，請在首次執行前明列 branchScopes。code-review-and-quality 必須覆蓋所有變更，並依風險加入對應前端 Skill。每個範圍需要兩個獨立審查席次，另有覆蓋和候選問題驗證，使用 reviewer 和 verifier 模型，可能額外計費。

```powershell
uv run scripts/implementation.py source-review --root "$($run.root)" --policy D:/control/shop-policy.json --cli "$cli"
uv run scripts/implementation.py git-status --root "$($run.root)"
```

已有獨立審查時，可使用 `source-accept --root ROOT --review-plan FILE`。FILE 是同一份 branchReview.snapshot 與 branchReview.store 對應的 review-finalize-v1 計畫。控制器重新驗證原始證據、兩個 SHA、共同基準、覆蓋及結果，只接受完整 Deep Approve。回報 Comment、Request changes、Incomplete 或缺證據都不能交付。確認 deliveryStatus 為 approved，再對原工作目錄執行唯讀的 git apply --check。補丁與證據只保留在本機。

--slots 可用 1 到 3，--repairs 可用 0 到 3 且不得超過 policy.maxRepairs。--verifier-model 可另選驗收模型。角色 ID 必須同時符合授權和實際模型清單。認證方式見 [CLI 指南](CLI.zh-TW.md)。不會靜默切換到模擬。source 的 executionEnabled=true 只涵蓋隔離副本。

控制器在 Task 和 candidate SHA 都執行檢查。最後在整合版本跑 finalChecks，另啟動獨立 reviewer。通過才核對原 HEAD 和總變更範圍，於隔離基準檢查補丁可套用並記錄 patchSha256。git-status 會核對補丁與整合分支。測試失敗可在上限內重派，越界、缺少權限或未取得唯一回報會停止該 Task。保留失敗現場。不要用模擬的 git-resume 接管。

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
