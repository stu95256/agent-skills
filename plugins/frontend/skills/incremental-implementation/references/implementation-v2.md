# Implementation V2 獨立部署

保留完整的 `plugins/frontend/`。控制器使用同一個 Plugin 內的設計交接規格、派工執行環境與角色。部署目錄應位於受審專案外。從含有 `plugins/` 的目錄啟動，或以 `copilot --plugin-dir "$PWD/plugins/frontend" --agent frontend-implementation` 啟動 CLI 協調器。下列範例使用 Ubuntu Bash。

需要 Git、Python 3.10+ 和 uv。uv 會準備控制器宣告的 jsonschema 依賴。若環境已安裝 `jsonschema==4.26.0`，可改用 `python3`。選模與派工需要支援 ACP 模型切換的獨立 Copilot CLI 與私人 BYOK 設定，預設為 `~/.copilot/providers.json`。Ubuntu 請設定檔案權限為 600。程式檢查依專案準備 Node.js 等工具。

```bash
skill="$PWD/plugins/frontend/skills/incremental-implementation"
controller="$skill/scripts/implementation.py"
uv run "$controller" plan "$skill/references/plan.example.json"
uv run "$controller" runtime --models
uv run "$controller" runtime --pick
```

[範例計畫](plan.example.json) 僅用於預覽。[計畫規格](protocol.schema.json) 與 [設計交接規格](../../frontend-design-workflow/references/handoff.schema.json) 隨插件提供。互動選單輸出三個角色的 `selection.models` 與 `selection.efforts`，不會啟動模型或授權執行。自動化請用 `runtime --models`。輸入一個模型編號讓三個角色共用，或以空格分隔各角色的編號。effort 可逐一選擇，也可輸入 `all high` 等選單列出的共用等級。沒有可選等級的模型會自動使用 `default`。選擇 `default` 會略過推理強度旗標。

## 從已核准的計畫產生補丁

使用明確核准的設計、獨立審查過的計畫與外部 policy。核對目標 Git 提交、計畫和設計摘要、授權讀寫範圍、檢查器及各角色可用的 BYOK 模型。不要自行簽發授權。控制器會將核准的資料傳給供應商，可能計費。

```bash
# repo、plan、design、policy 應指向已核對的絕對路徑。
inputs=("$plan" --repo "$repo" --design "$design" --policy "$policy")
uv run "$controller" doctor --repo "$repo"
uv run "$controller" source-check "${inputs[@]}"
# 確認 source_preflight 與授權後才執行
uv run "$controller" source "${inputs[@]}" --interactive
```

使用輸出中的 `root` 檢查進度。中斷時使用原始輸入與原始 root 執行 `source-resume`。完成後確認 `deliveryStatus` 為 `ready`，並對目標工作目錄執行唯讀補丁檢查。提供 `reviewHandoff` 供後續獨立審查，不啟動 Branch Review。產物為本機補丁，不會自動套用、推送或建立 PR。

```bash
uv run "$controller" git-status --root "$root"
git -C "$repo" apply --check "$patch"
```

## 互動設定與無人值守

使用者偏好儲存在 `~/.config/agent-skills/implementation.json`。只保存三個角色的模型與推理強度、平行 Task 數、修復上限、Worker 並行上限及啟動間隔。首次使用由專案 Policy 與共用 `dispatch.json` 帶入。Review 的 `review.json` 獨立管理。

### 選擇方式

- **VS Code Chat 與 Copilot CLI Agent** 執行 `source-check --preferences`，列出 `previous`、`proposal` 和無法沿用的 `conflicts`。首次只顯示建議值。問「是否修改實作設定？」。沿用時若有衝突，明確確認替代值。修改時按實作、驗收、實作審查逐一詢問模型與強度，再詢問 Task 數、修復上限、並行上限及間隔。每次只問一題，僅列出 `options` 提供的選項。固定值可直接顯示。取得執行確認後，將完整的 `proposal` 物件依選擇更新並寫入目標倉庫外的私人 JSON 檔。用同一份 `--settings FILE` 執行 `source-check` 與 `source`，需記住選擇時在 `source` 加上 `--remember`。取消即停止。Agent 不使用終端機互動模式。
- **人員操作的終端機** 在 `source` 加上 `--interactive`。最後確認才儲存並執行，Enter 取消。選單走 stderr，stdout 保留 JSON。
- **無人值守** 在 `source-check` 和 `source` 都使用 `--unattended`，採用 Policy 預設與共用派工設定，可指定個別 CLI 參數。要完全固定六個設定欄位，改用 `--settings FILE` 且省略 `--remember`。兩種方式都不讀寫互動偏好。舊指令未指定模式時仍沿用非互動預設。不要混用模式或將個別參數與設定檔合併。

### 外部授權與選項

`models` 和 `efforts` 是各角色的核准預設組合，省略強度代表 `default`。額外組合須由授權方加入 Policy 的 `roleOptions`。以下是可選欄位範例，請替換為實際 BYOK ID。

```json
{
  "roleOptions": {
    "reviewer": {"provider/model": ["high", "medium"]}
  },
  "maxSlots": 2,
  "maxConcurrency": 3,
  "minLaunchInterval": 5
}
```

每個模型只開放所列強度與原核准組合。互動選單會核對 Copilot ACP 清單，實際執行前再次驗證。普通 `source-check` 只驗證本機輸入。超出授權的明確選擇會被拒絕。若沒有可用組合，請回報需要更新的授權或模型清單。偏好不能修改 Policy、檔案範圍或檢查項目。

`slots` 為 1～3，`repairs` 為 0～3 且受 `maxRepairs` 限制。`max_concurrency` 是正整數或 `"unlimited"`，`launch_interval` 是非負秒數。預設 2 個 Task、修復 1 次、同時 6 個 Worker、間隔 10 秒，依共用設定及授權上限調整。Task 依賴與寫入衝突仍會限制並行。

### 控制器回傳

外部調度器讀取 `status`、`nextAction` 與可用時的 `root`。不要依退出碼判定已交付。這是本機接口，尚未連線 Multica。

| nextAction | 下一步 |
|---|---|
| confirm_settings | 等待使用者確認建議或調整選項 |
| run_source | 預檢完成，核對授權、資料揭露及費用後才能執行 |
| monitor / check_status | 透過 git-status 查看原工作，不重複啟動 |
| resume | 確認舊程序結束，以原始輸入和 root 執行 source-resume |
| quarantine | 保留現場，先查明程序狀態，不自動重試 |
| inspect / stop | 檢查錯誤或停止，缺少決策時提供選項 |
| check_patch | 核對 deliveryStatus、摘要，對目標目錄做唯讀 git apply --check |

新工作會在執行紀錄的 `settings.selection` 固定確認值。恢復時不重新選模或讀取互動偏好，也不接受新的派工參數。舊工作若缺少 selection 則依原 Policy 與既有恢復規則處理。
