# V2 計畫檢查與隔離實作

要根據已核准的 Plan 產生實際前端原始碼補丁，請使用 [source-check 與 source](SOURCE.zh-TW.md)。以下兩種 lab 使用內建測試專案。

在 agent-skills 根目錄執行。需要 Git、Python 3.10+ 和 uv。首次使用 uv 可能下載宣告的 jsonschema 相依套件。已安裝 jsonschema 4.26.0 時也可以用 python 直接執行。doctor、plan、validate 維持唯讀。M2 模擬只寫指定的本機 SQLite 帳本與控制器鎖，不啟動模型、不建立 worktree 或 PR。

## M4 訂單頁平行實驗

需要 Git 支援 merge-tree --write-tree、Node.js 18+、Python 3.10+ 和 uv。從原始碼根目錄執行。先用固定回應檢查本機環境，過程不啟動模型，Git、SQLite 和 Node 測試都會實際執行。

```powershell
$run = uv run scripts/implementation.py orders-lab --offline | ConvertFrom-Json
$run.queue | Format-Table task,attempt,phase,fork,head,candidate
$run.projectChecks | Format-Table stage,taskId,checks,exitCode,sha
uv run scripts/implementation.py plan $run.plan
uv run scripts/implementation.py git-status --root $run.root
```

每次執行都在暫存目錄建立獨立專案。引擎將內建需求與實際基準 SHA 寫入 plan.json，通過 V2 Schema、契約圖與檔案互斥檢查後認領任務。專案沿用 [orders.mjs](../../engine/fixtures/orders/orders.mjs) 的查詢與狀態管理，使用本機 data.json 模擬 API。每個 Worker 只能回傳一份欄位受限的 JSON。引擎不執行模型提供的程式碼。

| Task | 寫入 | 驗收 | 前置 |
|---|---|---|---|
| T1 | query.json | 使用 items 和 status 讀取訂單 | 既有 orders.v2 |
| T2 | filters.json | 預設已付款，清除後顯示全部 | T1 |
| T3 | table.json | 空結果顯示「查無訂單」 | T1 |
| T4 | page.json | 清除按鈕重設篩選並更新清單 | T2、T3 |

預設兩個槽。T2、T3 的實作者可同時執行，驗收、審查與候選整合由控制器依序處理。每個 Task 和候選各執行一次 check.mjs。尚未完成的模組使用固定替代值。最終檢查要求四份真實檔案都在最終 SHA 中，並另開一次審查。最終審查未通過時保留已整合成果，整體標示 failed。離線模式的角色判定都是模擬，不能當成模型審查證據。

依下一節查到可用模型 ID 後可切到獨立 CLI。正常執行會開 **13 個 session**，修復可能增加呼叫與費用。每個角色可分別選型。明確使用 --offline 才會切到固定回應。

```powershell
$run = uv run scripts/implementation.py orders-lab --cli "$cli" --model "$primary" --reviewer-model "$review" --slots 2 --repairs 1 | ConvertFrom-Json
```

--slots 可選 1 或 2。--repairs 可選 0 到 3，預設每項最多修復一次。設定欄位錯誤、測試斷言失敗或明確 FAIL 會保留舊工作樹，將前次內容與問題送到新的嘗試。協定、模型、認證或環境異常不自動重試。下游只會在前置任務整合後啟動。失敗時不要用 git-resume 接管。

成功後可在本機預覽最終候選。只對該候選目錄啟動伺服器。在瀏覽器開啟 http://127.0.0.1:8765/，選擇已取消，再按清除篩選，應看到 A101 和 A102。按 Ctrl+C 停止伺服器。

```powershell
if ($run.status -eq 'completed') {
    $tip = $run.queue | Where-Object candidate -eq $run.integrationHead
    $site = Join-Path $run.root ("m-" + $tip.token)
    uv run python -m http.server 8765 --bind 127.0.0.1 --directory "$site"
}
```

cleanup 只清理已整合、內容未變動的工作樹。先前修復嘗試仍留在實驗目錄。自動測試可另外設定 M4_TEST_ORDERS_CLI 為獨立 CLI 路徑，執行下方離線重現指令，檢查 test_real_orders。此測試使用 127.0.0.1 固定回應端點。

## M4 從 VS Code Chat 或 Copilot CLI 啟動

在 agent-skills checkout 的終端或具備終端權限的 Chat 中執行同一支控制器。正式專案產生隔離補丁請走 [source-check 與 source](SOURCE.zh-TW.md)（或部署後的 `frontend-implementation` 外掛入口）。以下 lab 命令只送出內建按鈕或訂單頁題目、相關程式片段、測試倉庫識別及必要回報，不讀業務專案或接受任意 Plan。

```powershell
# PATH 已指向獨立 CLI 時可省略 --cli 和路徑
$cli = (Get-Command copilot -CommandType Application).Source
uv run scripts/implementation.py runtime --cli "$cli"
uv run scripts/implementation.py runtime --cli "$cli" --models
```

Implementation 派工一律使用 BYOK。若遇到 copilot-shim，請省略 `--cli` 讓程式尋找獨立 CLI，或指定可信任的絕對路徑。預設讀取 `~/.copilot/providers.json`，也可用 `COPILOT_PROVIDERS_CONFIG` 指定私人設定檔。Ubuntu 上限本人讀寫，請設為 `chmod 600`。遠端供應商會收到任務資料且可能計費。

`runtime --models` 透過 `copilot --acp --stdio` 取得 `provider/id` 與切換到各模型後可選的 effort，不送出推論提示。`runtime --pick` 會詢問實作、驗證與審查三個角色，可輸入一個共用編號或三個編號，可各自選 effort，或輸入 `all high` 等共用等級套用到剩餘角色。回傳的 `selection.models` 與 `selection.efforts` 供核對，不能自動授權。選 `default` 時不傳推理強度旗標。Lab 可用 `--effort` 設定共用等級，另以 `--verifier-effort` 和 `--reviewer-effort` 覆寫。正式 source 只使用已核准的 policy。

只複製 `plugins/` 部署時，請在 `plugins/frontend/skills/incremental-implementation/` 目錄執行 `uv run scripts/implementation.py runtime --pick`。也可在已安裝 `jsonschema==4.26.0` 的 Python 3.10+ 環境中用 `python3 scripts/implementation.py`。實際任務依檢查項目準備 Git、Node.js 或其他工具。

VS Code Chat 可使用 [frontend-implementation-lab 提示檔](../../../../.github/prompts/frontend-implementation-lab.prompt.md)。在 Copilot CLI 互動模式可要求讀取並執行同一份提示檔，或直接貼上這段指令。

> 在 agent-skills 根目錄執行 uv run scripts/implementation.py runtime --models。列出可用的 BYOK 模型，讓我選擇實作、驗收與審查模型和推理強度。選定後執行下方 copilot-lab 命令，報告三個 session、檢查結果和 integrationHead。失敗時保留 root，停止派工，不做 PR。

```powershell
$primary = Read-Host '實作與驗收模型 ID'
$review = Read-Host '審查模型 ID'
$run = uv run scripts/implementation.py copilot-lab --cli "$cli" --model "$primary" --reviewer-model "$review" | ConvertFrom-Json
$run | ConvertTo-Json -Depth 8
if ($run.status -eq 'completed') { git -C "$($run.root)/repo" show integration:button.html }
```

可用 --verifier-model 指定驗收模型。兩個可選角色預設沿用 --model，每次仍開新 session。只接受清單上的明確 ID，模型回報缺失或不符會停止。每個程序預設限時 120 秒，可用 --timeout 調整。三個角色均無工具，控制器只寫符合白名單的 button.html。驗收與審查分別取得同一份提交內容，兩者都通過才建立候選。events.detail 保存成功回報摘要與理由，queue.evidence 顯示失敗原因。模型文字一律視為資料。

executionEnabled=false 表示未開放業務倉庫寫入。simulation=false 表示採 CLI 傳輸，無法證明供應商背後是真模型。以 git-status 查詢、cleanup 清理已完成的工作樹。實驗中斷時保留現場，M3 git-resume 不允許接管。重跑會另開實驗並可能再次計費。

### 離線重現

一般測試使用假的 CLI。把 M4_TEST_CLI 設為獨立執行檔的絕對路徑即可加跑真 CLI 與 127.0.0.1 的固定回應測試。測試暫時使用 BYOK 離線設定，不需要 GitHub 認證，也不測模型推理品質。

```powershell
$env:M4_TEST_CLI = $cli
uv run --with jsonschema==4.26.0 python -m unittest discover -s tests -p 'test_implementation*.py' -v
```

Ubuntu 可用同一條測試命令，前綴 `M4_TEST_CLI="$(command -v copilot)"`。確認 test_real_binary 顯示 ok。跳過測試不能作為該平台的驗收證據。

## M3 隔離 Git 實驗

M3 在系統暫存目錄建立新的本機 Git 倉庫，實際寫入 Task 分支、提交、候選工作樹和 integration 分支。只接受 V2 計畫來決定依賴與互斥，使用合成文字檔模擬實作，不使用計畫的目標倉庫、指定檔案或檢查命令。需要支援 git merge-tree --write-tree 的 Git。請只操作自己建立且受信任的實驗目錄。

```powershell
$plan = 'workflows/implementation/docs/implementation-v2/plan.example.json'
$run = uv run scripts/implementation.py git-lab $plan --slots 2 | ConvertFrom-Json
$lab = $run.root
$run.queue | Format-Table task,attempt,phase,fork,head,candidate
git -C "$lab/repo" log --oneline --graph integration
uv run scripts/implementation.py git-status --root $lab
```

命令開始時在 stderr 顯示 M3 lab 路徑，即使中途關閉仍可找回。stdout 為 JSON，realGit=true 表示已啟用隔離 Git，simulation=true 與 executionEnabled=false 表示沒有執行真實業務任務。completed 只證明合成資料通過檢查。queue 的 fork 是任務建立時的基準，base 是排到整合時的基準。candidates 提供符合 V2 格式的檢查紀錄。

每次派工使用 t- 加租約識別碼作為分支和工作樹名稱。模擬 Worker 只寫入指定的合成檔。控制器序列化 Git 操作，在 m- 開頭的 detached 工作樹核對候選雙親、變更檔和內容。SQLite 先持久化 intent，才以預期舊 SHA 推進 integration。若程序在此中斷，確認原控制器已結束，再用相同計畫接續。

```powershell
uv run scripts/implementation.py git-resume $plan --root $lab
```

若 integration 已是候選 SHA，只補登帳本。仍在舊 SHA 時重驗並嘗試推進。遇到第三個 SHA 時阻擋操作。尚未寫入 intent 的中斷工作保留原工作樹，以新 attempt 重跑。已完成與失敗皆為終態，不能直接重跑同一帳本。

以下兩條命令各建立不同實驗。第一條讓同時分岔的兄弟 Task 改同一個合成檔，第二條故意讓 T2 的候選檢查失敗。預期為 failed、退出碼 1，保留現場。

```powershell
uv run scripts/implementation.py git-lab $plan --slots 2 --conflict
uv run scripts/implementation.py git-lab $plan --reject T2
```

只清理成功整合且通過歸屬、內容和狀態檢查的 Task 及候選工作樹。清理時不要讓其他程序寫入該目錄。保留倉庫、分支、帳本與中斷的嘗試。遇到未知檔案、ignored 檔案或版本偏移就停止。不要將實驗資料夾當成長期保存區。

```powershell
uv run scripts/implementation.py cleanup --root $lab
```

## M2 模擬調度

以下 PowerShell 指令在本機暫存目錄使用全新帳本，讓 T2 第一次失敗。完成後 T2 的 attempt 為 2，其他 Task 為 1。

```powershell
$env:PYTHONUTF8 = '1'
$plan = 'workflows/implementation/docs/implementation-v2/plan.example.json'
$db = Join-Path $env:TEMP ("orders-" + [guid]::NewGuid().ToString() + ".sqlite")
uv run scripts/implementation.py run $plan --simulate --db $db --slots 2 --fail T2:1
uv run scripts/implementation.py status --db $db --history
```

若要測試中斷，可另開一輪。執行期間按 Ctrl+C，或在第二個終端以印出的完整路徑取代 $db 後執行 cancel。等狀態變成 paused 或 cancelled 後再 resume。

```powershell
$db = Join-Path $env:TEMP ("orders-" + [guid]::NewGuid().ToString() + ".sqlite")
Write-Output $db
uv run scripts/implementation.py run $plan --simulate --db $db --delay-ms 10000
# 另一個終端
uv run scripts/implementation.py cancel --db $db
# 回到原終端
uv run scripts/implementation.py status --db $db
uv run scripts/implementation.py resume $plan --simulate --db $db
```

- 每個帳本只對應一次模擬。父目錄須存在，使用可信本機磁碟，避免雲端同步或共用資料夾。禁止覆蓋原帳本。執行時勿移動或刪除 .controller 鎖檔。強制中斷後帳本可能仍顯示 running，resume 會先取得控制器鎖，核對原始 Plan 位元組摘要，才回收中斷的模擬租約。
- --slots 限制同時執行的模擬 Worker，預設 2。--delay-ms 可設 1 至 60000，每次嘗試預設 100 毫秒。--fail TASK:COUNT 可重複指定不同任務，COUNT 為 1 至 4。連續四次失敗後該項 failed，獨立工作繼續，受影響的後續任務列為 blocked。
- completed 和 failed 是終態，若要重跑請用新的資料庫。resume 保留原本的容量、失敗注入、累計失敗及已完成成果。run、resume 僅在模擬完成時退出 0。cancel 是取消請求，可能先回報 cancelling。status 查詢成功與模擬本身成功是兩件事。
- simulation=true、executionEnabled=false 代表只走狀態機。verifying 到 integrated 是同筆交易中的模擬事件，不代表實際驗證、審查或 Git 整合。假 Worker 在同一程序內使用執行緒，不能把這種租約回收方式直接套用到外部 CLI。

在 Windows 可用下列命令一起驗證 M1 與 M2。

```powershell
$env:PYTHONUTF8 = '1'
uv run --isolated --with jsonschema==4.26.0 python -m unittest discover -s tests -p 'test_implementation*.py' -v
```

## M1 唯讀試跑

```powershell
uv run scripts/implementation.py doctor --repo .
uv run scripts/implementation.py plan workflows/implementation/docs/implementation-v2/plan.example.json --slots 2
uv run tests/test_implementation_v2.py -v
```

doctor 要求已經有 commit 的 Git 工作樹根目錄。用實際前端專案路徑取代句點可查看根目錄腳本、鎖檔與工具盤點。inventory_only 不證明有 CLI 登入權限。shim 表示 PATH 指向 VS Code 啟動器。

plan 將已寫好的[結構化 Plan](plan.example.json) 轉成依賴圖、驗收責任表、互斥清單和模擬批次。它不從自然語言生成 Task。預設 2 槽，支援 1 至 64 槽，預覽最多 1000 個 Task。每份輸入上限 4 MiB。預覽假設同批任務全部整合後才計算下一批，不代表日後動態排程的實際順序。

範例輸出 preview_only，先 T1，再 T2 與 T3，最後 T4。exclusions 列出共享寫入或讀寫資源，即使依賴已限制先後也會列出。引擎不會猜測未宣告的共用快取或契約。若雙方有產出依賴，必須由 requires 或 after 明示。

## 核對實際計畫

```powershell
uv run scripts/implementation.py validate ./plan.json --repo D:/projects/shop --design ./design.json --policy D:/control/shop-policy.json
```

範例檔的摘要和基準均為虛構值，只供 plan。實際資料要求如下。

1. design.json 使用[設計交接格式](../../../design/skills/frontend-design-workflow/references/handoff.md)，狀態為 approved。Plan 的 designId、revision、digest 要對應其確切位元組，baseSha 使用目標 HEAD。acceptance.source 和 tasks.sources 使用設計的決策或證據 ID。額外程式證據請先登記到設計證據清單。
2. reads 與 writes 使用相對 repo 的明確檔案路徑與正斜線。基準尚無的讀取目標必須有上游 Task 負責寫入。新檔可以列在 writes。未提交的本機修改不會成為基準。檢查 HEAD 和本機連結不代表可以省略日後隔離環境的實際檔案核對。
3. 由可信任的控制端在專案外提供 policy。repo 使用 doctor 的 repo 欄位，planHash 使用經確認的 plan 原始檔 SHA-256，designDigest 使用設計原始檔 SHA-256，均為小寫十六進位。可用 PowerShell 的 `(Get-FileHash ./design.json -Algorithm SHA256).Hash.ToLowerInvariant()` 核對。換行或編碼不同也會改變摘要。scope 是獨立允許的寫入路徑，checks 是已登記的驗證 ID 集合。

```json
{
  "repo": "D:\\projects\\shop",
  "planHash": "<替換為已確認的計畫摘要>",
  "designDigest": "<替換為已確認的設計摘要>",
  "scope": ["src/orders/query.ts", "src/orders/filters.ts", "src/orders/table.ts", "src/orders/page.ts"],
  "checks": ["AC1", "AC2", "AC3", "AC4", "typecheck", "build", "integration"]
}
```

此檔只比對輸入來源及允許清單，不能證明檔案提供者的身分，也不能授予執行權。不要依未審查的 Plan 自動產生授權。驗證器不執行 checks，也不判斷兩份證據是否真的代表前後端。需求語意、涵蓋程度、產品決策和隱性相依仍須獨立查核。

正常命令退出碼 0。validate 成功狀態為 needs_independent_review。輸入或檢查錯誤回傳 blocked 和退出碼 1，命令列語法錯誤由 argparse 回傳 2。預覽和模擬均為 executionEnabled=false。後續見[正式規格](SPEC.zh-TW.md)。

## 派工偏好

平常直接沿用使用者設定，無須逐次詢問。`runtime --models` 的 `scheduling` 會顯示設定。預設同時最多 6 個 worker，啟動間隔 10 秒。需要單次調整時，在派工指令加上 `--max-concurrency 3 --launch-interval 0.5`。`unlimited` 只解除 worker 數量限制，仍遵守 `--slots`、相依性與驗證順序。各次執行分開計算。

使用者明確要求儲存時，從 Plugin 根目錄執行 `python3 runtime/copilot/settings.py --max-concurrency 3 --launch-interval 0.5`。省略參數可查看設定，`--reset` 可恢復預設。
