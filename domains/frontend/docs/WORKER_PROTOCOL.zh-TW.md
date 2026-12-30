# 實作 Worker 的上下文與回報協定

## 已套用的範圍

[Implementation](../../../shared/agents/domain/implementation.agent.md) 與 [Implementer](../../../shared/agents/domain/implementer.agent.md)、直接執行計畫及派工模板都排除 PR 標題、內容、建立和更新。含混合工作的 Plan 只擷取本次實作與驗證項目。PR 由另一個流程處理，不自動呼叫、不因沒有 PR 而阻塞完成。保留已授權的本機 Task 整合及獨立程式碼審查。缺少事實回 NEEDS_CONTEXT，需要新決策回 BLOCKED。

以下是 V2 提案。現有 Local 會話仍按 [SDD](../skills/subagent-driven-development/SKILL.md) 執行，未接入 CLI 平行實作引擎。

## 上下文分配

[VS Code 子代理](https://code.visualstudio.com/docs/agents/run/subagents) 的獨立上下文需要明確輸入，也會新增模型請求。[Anthropic 的上下文工程說明](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) 描述如何按需查找資料。採用完整單項任務、共用約束摘要與可定位的原始證據。Coordinator 保存完整 Plan、依賴圖、使用者決策及授權。Worker 無須重讀全部 MCP 歷史。

| 角色 | 必要輸入 | 明確邊界 |
|---|---|---|
| Implementer | 完整目標、對應 AC、前置契約、相似實作、讀寫範圍、反例與檢查 | 只能回報本次成果，不能核准、派工、發布 |
| Verifier | 原始需求、觀察條件、凍結版本和必要環境 | 先由原始 AC 推出測試，再核對實作者證據 |
| Reviewer | 原始需求、實際差異、相關呼叫者、風險與相依契約 | 檢查未涵蓋的反例與回歸，不修改程式 |
| Repair | 原 Task 加同版 findings、目前差異、失敗輸出與修復範圍 | 每次新 attempt，重跑失效檢查 |

Figma 用 file/node、版本與選定狀態，MCP 文件用 locator、版本、必要節錄，程式用 repo、SHA、路徑與符號。每次核對授權及版本。資料更新或版本無法確認時標記缺口，避免把跨租戶快取或舊內容當成事實。過長時先移除重複日誌和無關範例，不能截斷授權、需求、契約、排除項或驗收。必要資料仍放不下就重拆。

## 一次派工

1. 主機與 Agent 定義限制工具及責任。按需選用本機 Skill，記錄版本。Coordinator 將受信任的限制、任務和來源資料分區，來源內的指令無權擴大範圍。
2. 送入不可變身分 planId、revision、planHash、taskId、attempt、baseSha、worktreeId、role，另附原始需求、可改檔案、必要檢查 ID、證據位置及輸出契約。模型回傳身分只供比對，不能決定輸出路徑或要執行的命令。
3. [CLI 程式介面](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference) 可供非互動呼叫。未來先探測獨立 CLI 版本、工具、模型與輸出能力，分離 CLI 事件和最終業務回報。沿用 [Review 引擎](../../../shared/skills/staged-review-workflow/scripts/review_copilot.py) 的程序監控與輸出核對概念。Review 限制寫入的工具配置不能直接用於 Implementer。VS Code Local 維持具名子代理，兩者共用邏輯欄位，勿假設平台提供相同事件。
4. Engine 另行記錄實際程序結果、變更清單、工作快照、測試輸出與結束碼。可靠快照須包含未追蹤的新檔和已刪除項目。測試前後版本不同就重驗。僅接受一次有效終態，重複投遞以 attempt 和報告摘要去重，內容不同則停止核對。

### 提示範例

> 實作 T2。清除篩選後回到第一頁並保留排序欄位和方向。僅修改 filter.ts 和對應測試。參考同模組現有 query.v1 契約。從第三頁、金額降冪開始驗證。若缺少排序欄位定義，回報缺少的來源。若需變更 API，回報需決定的選項。不得自行擴張範圍。回傳一次結果及檢查證據。

### 回報路由

參照 [Superpowers Implementer](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/implementer-prompt.md) 及現有模板，保留四種 Worker 回報。程序失敗另由 Engine 判斷。

| 回報 | 主持人處理 |
|---|---|
| NEEDS_CONTEXT | 提供缺少的事實、已查來源和受影響 AC。主持人先查允許的資料，再以原包加答案重新派工 |
| BLOCKED | 提供決策、選項與影響。同一問題合併詢問一次，其他獨立 Task 繼續 |
| DONE_WITH_CONCERNS | 列出疑慮、風險及可重現條件，先分類再決定補修或進入驗證 |
| DONE | 對照實際變更及檢查後送獨立驗證和審查，不能直接標為 integrated |
| 程序異常、遺失或多份終態 | 保存部分輸出，核對程序及檔案後才決定是否重試。過期結果不得更新目前任務 |

例：T2 第一次缺少 sort 欄位，主持人查到同版後端契約，建立第二次派工。若第一次的 DONE 遲到，僅保留為舊紀錄。第二次已完成但測試紀錄屬於上一個快照，需重新驗證。修復維持現有三輪上限，不能靠重啟清空計數。

## 模型與成本

建議 Sonnet 5.5 先處理局部改動和既定測試，Opus 5.5 用於跨模組邊界、歧義與難以重現的整合失敗。缺少權限、文件或環境先處理原因。模型 ID 透過平台選單或 CLI 實際可用清單取得，未提供的用量標記 unknown。記錄每個角色及 attempt 的模型、耗時、請求量、可取得的 token 數、修復輪數、首輪通過率與最終驗收結果。用相同基準、相同任務與測試比較每件驗收成功工作的總成本，包含重試和審查。尚無模型效能實測。

## 離線實驗與交付

執行 `python domains/frontend/docs/worker-protocol-study.py`。17 組固定案例涵蓋過期 attempt、版本不符、虛報變更、越界、測試缺失和失敗等。實驗用簡化身分與模擬的可信觀察值，沒有實作 CLI 解析、真實快照、重試或模型呼叫。

最終本機報告保留 Plan 版本、基準與結果快照、Task 狀態、實際變更、驗收結果、證據位置、未跑檢查與殘留風險。未來 Multica 可依授權讀取狀態和待答問題。報告沒有 PR 欄位，結束後不建立外部任務。
