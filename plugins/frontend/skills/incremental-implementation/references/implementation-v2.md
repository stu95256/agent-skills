# Implementation V2 獨立部署

保留完整的 `plugins/frontend/`。控制器使用同一個 Plugin 內的設計交接規格、審查引擎與角色。部署目錄應位於受審專案外。從含有 `plugins/` 的目錄啟動，或以 `copilot --plugin-dir "$PWD/plugins/frontend" --agent frontend-implementation` 啟動 CLI 協調器。下列範例使用 Ubuntu Bash。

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
uv run "$controller" source "${inputs[@]}"
```

使用輸出中的 `root` 檢查進度。中斷時使用原始輸入與原始 root 執行 `source-resume`。完成實作後，若已授權 `branchScopes`，執行獨立分支審查。只有 `deliveryStatus` 為 `approved` 才能視為通過。產物為本機補丁，不會自動套用、推送或建立 PR。

```bash
uv run "$controller" git-status --root "$root"
uv run "$controller" source-review --root "$root" --policy "$policy"
```

## 派工偏好

平常直接沿用使用者設定，無須逐次詢問。`runtime --models` 的 `scheduling` 會顯示設定。預設同時最多 6 個 worker，啟動間隔 10 秒。需要單次調整時，在派工指令加上 `--max-concurrency 3 --launch-interval 0.5`。`unlimited` 只解除 worker 數量限制，仍遵守 `--slots`、相依性與驗證順序。各次執行分開計算。

使用者明確要求儲存時，從 Plugin 根目錄執行 `python3 runtime/copilot/settings.py --max-concurrency 3 --launch-interval 0.5`。省略參數可查看設定，`--reset` 可恢復預設。
