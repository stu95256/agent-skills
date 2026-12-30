# Plan 拆解、平行調度與合併研究

本文件是架構提案。第一版建議用依賴圖控制開工、資源限制控制並行度、單一佇列控制整合分支。保留現有 [Implementation](../agents/implementation.agent.md) 的驗證、審查、修復與最終驗收。所有 Git 寫入仍依執行時授權。以下未啟動任何 Worker。

## 原始碼與採用範圍

| 參考 | 觀察 | 採用方式 |
|---|---|---|
| [Spec Kit 任務模板](https://github.com/github/spec-kit/blob/571736d35db0f0611f2faf90bc0703f2eb632670/templates/tasks-template.md#L14) | 按可獨立驗收的故事分組，用 P 標記不同檔案且無依賴的任務 | 用驗收條件決定切點，另查共用契約 |
| [GSD Core 就緒條件](https://github.com/open-gsd/gsd-core/blob/a6553810a5df934d7bf37b6e3c09c73bae7c2f76/gsd-core/workflows/execute-phase/steps/ready-wave-gate.md#L7) 與 [合併後檢查](https://github.com/open-gsd/gsd-core/blob/a6553810a5df934d7bf37b6e3c09c73bae7c2f76/gsd-core/workflows/execute-phase/steps/post-merge-gate.md#L3) | 可運行和有依賴完成證據是兩件事，整批合併後再跑測試 | 子任務需要可達的整合 commit。將整合檢查前移到候選版本 |
| [Wave Executor](https://github.com/mohamedwaleed/agent-orchestrator/blob/5445af144773374450d933f05851d2018724ae25/packages/core/src/execution/wave-executor.ts#L99) | 依序準備 worktree，限制同批執行數，另設合併階段 | Git 工作區管理由單一程序負責，實作可並行 |
| [Symphony 排程器](https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/lib/symphony_elixir/orchestrator.ex#L796) | 依序挑選、判斷可派工性、追蹤執行與重試 | 保留容量、認領、復原機制，任務優先序按本地規則 |
| [Gas Town 批次處理](https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/internal/refinery/batch.go#L202) 與 [二分](https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/internal/refinery/batch.go#L487) | 整批失敗可重試，再拆分並帶入已知通過前綴 | 當整合測試成為瓶頸才實作批次，保留交互問題的回報 |
| [GitHub Merge Queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue) 與 [Zuul](https://zuul-ci.org/docs/zuul/10.2.0/config/pipeline.html) | 在前序變更之上測試候選組合，前序被撤回會影響後方結果 | 第一版只維護一個有效候選。日後可投機並行測試多個前綴 |

## 1. 拆解算法

1. 把已核准 Plan 的需求、排除項、API 版本與驗收條件編號。拒絕混用不同 revision。每條驗收至少有一個 Task 和一個可觀察檢查。
2. 追查目標模組的實際引用。先辨識共用型別、生成 API、路由、翻譯、權限、快取鍵等會影響多人的契約。如果有多個消費者，將最小穩定契約放入前置 Task。所有中間版本要能建置，例如先增加相容欄位，等消費者切換後再移除舊欄位。
3. 以可驗收能力為單位。元件、它的測試和專用文案通常屬同一 Task。只有具備獨立輸入、明確產出、驗收及寫入範圍才另開 worktree。若兩項必須同時修改才能建置，合併為同一 Task 或先抽相容介面。
4. 建兩種關係。需要另一項成果才可實作，建立有向依賴。只是同時寫同一檔、共用連接埠或測試租戶，建立互斥資源或配置獨立資源。不要為節省時間漏掉間接讀寫，例如不同檔案卻修改同一 query key 語意。
5. 先驗證未知 ID、重複 ID、自我依賴與範圍，再用 Kahn 拓撲排序。移除所有入度為零的節點後若有剩餘，從殘圖找強連通分量，分清真正的循環與被它阻塞的下游。僅前者需要重拆。圖遍歷為 O(V+E)，不包含分析程式碼或展開路徑的成本。

### 示範資料

```yaml
id: E
plan_revision: 3
depends_on: [B]
requires: [orders.client.v2]
provides: [orders.query]
write_scope: [src/orders/useOrders.ts, src/orders/useOrders.test.ts]
read_scope: [src/orders/client.ts, src/orders/types.ts]
exclusive_resources: []
acceptance_ids: [AC03]
checks: [orders-query-test, typecheck]
```

範例中的檢查名稱由專案設定映射到實際命令。調度器另存 plan_hash、attempt、base_sha、task_head、candidate_sha、證據位置和整合結果。沿用現有 [SDD 帳本](../../../domains/frontend/skills/subagent-driven-development/SKILL.md)，以每項 Task 的狀態取代單一 current_task 作為進度依據。只有調度器更新共享紀錄。

## 2. 平行調度

用拓撲層級顯示 Wave，實際以完成事件釋放後續工作。給定整合分支最新已驗證版本 I，Task 可派工的條件如下。

- 每個前置 Task 均為 integrated，產出已包含在 I 且契約版本相符。實作完成、通過單元測試或 Review 都不足以放行。
- 有空槽，未被其他程序認領。以 plan、task、attempt 和租約識別本次執行。重啟時先查原程序、worktree 和 commit，過期回報不能覆寫新嘗試。
- 與活動工作沒有寫寫交集、會改變語意的讀寫交集或排他資源重疊。Windows 依檔案系統處理大小寫、別名、重新命名與目錄範圍。未判明的共用寫入採序列執行。檔案及契約保留到整合完成，測試連接埠等短期資源用完可釋放。
- 每次從就緒集合依等待時間、穩定 ID 選取能放入可用資源者，跳過暫時互斥者。避免首項阻塞整條佇列。收集真實耗時後再比較剩餘最長路徑優先。若全部停止且無執行者，輸出實際阻塞原因。
- 建議先允許 2 到 3 個實作槽，加 1 個整合槽。另限制測試 CPU 與模型總併發。失敗只封鎖受影響的下游，除非基準本身失效。

### 可重跑的排程實驗

執行 `node workflows/implementation/docs/schedule-study.mjs`。每列依序為情境、整合成本、實作槽數、整批耗時、動態 ID 耗時、動態最長路徑耗時。[模擬程式](schedule-study.mjs) 不讀寫 Git。

A 契約 → B client → E hook → F 資料轉換。A 同時解鎖 C 表格與 D 篩選。G 頁面等 C、D、F，H 最後做端到端驗收。假設 F 可獨立驗收，否則應併入 E。三組 A 至 H 的耗時分別為 slowC [3,3,12,5,4,5,4,3]、slowD [3,3,4,12,4,5,4,3]、balanced [3,3,5,5,4,5,4,3]。

| 情境 | 每項整合成本 | 實作槽 | 等整批 | 動態 ID | 動態最長路徑 |
|---|---:|---:|---:|---:|---:|
| slowC | 1 | 2 | 37 | 33 | 33 |
| slowC | 1 | 3 | 37 | 28 | 28 |
| slowC | 1 | 4 | 37 | 28 | 28 |
| slowD | 1 | 2 | 40 | 29 | 31 |
| balanced | 1 | 3 | 31 | 28 | 28 |
| slowC | 4 | 3 | 55 | 46 | 46 |

每個實作結束即釋放實作槽，整合另用單一 FIFO，完成時間相同依 ID 排序。動態 ID 每次挑目前可行的最小 ID。最長路徑以自身耗時加整合成本加最長子路徑排序。slowC 三槽時，B 在第 8 單位整合後 E 即可開工，無須等 C 到第 17 單位。slowD 兩槽反例中，先做較短的 C 讓 D 有機會在第 7 單位開工，避開後續整合擁塞。最長路徑估計沒有模型化共享整合槽，無法保證最佳。

這 24 組僅改變耗時、容量與整合成本，未模擬互斥、重試、環境準備或真實模型延遲。不可推論實際加速比例。上線前量測完成時間、Worker 等待、整合排隊、重跑率及模型用量。

## 3. 合併算法

1. 單一整合者取最新已驗證 I 與已審查的工作提交 T。核對基準祖先、寫入範圍、測試和 Review 對應的 SHA。發現越界或讀取的契約已改變，暫停該項並重新分析。
2. 用 [git merge-tree](https://git-scm.com/docs/git-merge-tree) 的 --write-tree 模式預檢。它可寫入 Git 物件，不更新工作目錄。區分正常、衝突、工具失敗。無文字衝突仍可能有語意問題。
3. 在隔離的整合 worktree 建立候選提交 M，父提交為 I、T。對 M 執行專案規定的型別、建置、受影響測試與必要的跨功能驗收。測試後確認沒有意外修改。不得只測 T 或測完後重建不同 SHA。
4. 驗證成功且整合分支仍指向 I 時才以預期舊值保護的方式推進至 M。整合分支由單一程序持有，避免直接移動其他 worktree 正在使用的分支。若 I 已變則重建重測。記錄 M 後才釋放依賴。若程序在更新分支後、寫入帳本前中斷，以候選 SHA、祖先關係及完整證據復原，避免重複合併。
5. 所有項目整合後再跑完整驗收和既有 Frontend Branch Review。目標基準若已移動，最終合併前仍須驗證新組合。實作交付止於本機成果、驗證證據與剩餘風險。PR 撰寫與建立均留給獨立流程，實作不自動觸發。

### 失敗定位

| 證據 | 處理 |
|---|---|
| 檔案或契約衝突 | 保留 I、T 和衝突範圍。交給負責該契約的修復工作，重新驗證及審查 |
| I 本身也失敗 | 暫停依賴此基準的合併，分辨環境或既有故障 |
| I 通過、T 在原基準失敗 | 回到原 Task，附失敗命令與證據 |
| I、T 各自通過，M 失敗 | 視為交互問題。比較原基準到 I 的變更及 T 共同接觸的契約，不能直接歸咎最後提交者 |
| 同一 SHA 重跑結果不一致 | 記錄不穩定測試，按專案規則處理，不以單次重跑掩蓋失敗 |

未來若測試昂貴再評估批次。固定相同基準與順序，先驗證失敗是否可重現。單一穩定故障且後續加入變更不會修復它時，才適合用通過前綴二分定位。若 A、B 單獨通過但合併失敗，要保留組合重現，不能放行兩半。縮小組合時維持依賴閉包，區分因缺少前置項而無法測試。多故障、非單調結果和不穩定測試均不可承諾對數次重跑。
