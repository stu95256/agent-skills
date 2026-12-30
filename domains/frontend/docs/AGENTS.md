# 前端 Agent 分工

`python scripts/build.py --plugin frontend` 會將角色建置到 `plugins/frontend/com.github.copilot/agents/`。確認實際載入來源的方式見[安裝指南](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md)。領域套件使用穩定的檔名作為 CLI ID，顯示名稱用於審查計畫。

| 顯示名稱 | CLI ID | 權責 |
|---|---|---|
| Frontend Design | `frontend-design` | 直接查詢指定 Figma 與 MCP，討論設計缺口並輸出交接資料 |
| Frontend Design Validator | `frontend-design-validator` | 選用的新會話，只讀核對同版設計、前後端證據與驗收條件 |
| Frontend Review | `frontend-review` | 頂層選定 Git 範圍與技能，透過終端機執行 Python 流程 |
| Frontend Reviewer | `frontend-reviewer` | 依單一工作包檢查完整指定範圍，也能讀取實作任務的審查檔案 |
| Frontend Security Reviewer | `frontend-security-reviewer` | 針對指定風險檢查安全與隱私證據 |
| Frontend Review Validator | `frontend-review-validator` | 依指定批次獨立驗證覆蓋或候選問題 |

## Staged 與 Branch Review

使用 `REVIEW_PLUGIN_DIR` 指向完整前端套件。啟動時檢查使用者、專案和其他 Plugin 有無相同 ID 或套用同一選擇名稱的角色。[CLI 會優先取用先載入的比對項目](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-agent-locations)，檔案存在本身無法證明 CLI 已正確選用。

Deep 與輕量模式遵循[批次派工協定](../../../workflows/review/skills/staged-review-workflow/references/batch-dispatch.md)。初審與驗證可分別指定 `REVIEW_MODEL`、`REVIEW_VALIDATOR_MODEL`，缺少設定時由 Coordinator 列出模型供使用者選擇。Python 依計畫啟動全新的 CLI 程序，僅掛載本次指定的 Worker 並停用其工具。程序取得當次凍結的證據及準則，不能派生其他角色。Quick 由目前 Agent 直接檢查、重驗快照並揭露沒有獨立驗證，不能給予正式核准。

保留 checkout 外的[證據紀錄](../../../workflows/review/skills/staged-review-workflow/references/runtime-and-evidence.md)，依 manifest 讀取必要的結果、失敗與待補資料。不得把返回碼、模型自評或檔案數量當成完整性判定。Azure DevOps 比對只在已連線且獲授權時讀取資料。缺少適用的 MCP 工具就註明略過。

## VS Code Local 工作流程

**Frontend Implementation** 用 `agent/runSubagent` 選用 Frontend Implementer、Frontend Verifier、Frontend Reviewer。共用的 Reviewer 使用任務報告和修復回合格式，無法直接執行的檢查交由父層安排。**VS Code Skill Creator** 以相同方式選用 Skill Trigger Evaluator 和 Skill Description Optimizer。各項呼叫傳入精確的 `agentName`、`description` 與完整 `prompt`。這兩個流程仍需 Local 相容環境，與 CLI 審查派工各自獨立。
