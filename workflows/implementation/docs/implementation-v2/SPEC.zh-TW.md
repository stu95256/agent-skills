# Frontend Implementation Workflow V2 規格

版本 2.0 草案，2026-12-30。下文的「必須」定義 V2 目標行為（舊版 V1 VS Code Local 子代理模式已移除，`Frontend Implementation` 統一透過獨立 Copilot CLI 執行 V2）。M1 至 M3 已提供[唯讀命令、本機模擬與隔離 Git 實驗](CLI.zh-TW.md)。M4 可從原始碼倉庫或獨立部署的 `plugins/frontend` 使用獨立 CLI 與指定模型，Git 寫入限於暫存倉庫。

**交付邊界**　一份已核准的 Plan 對應一條本機整合分支。完成時交付可追溯版本、驗收證據和剩餘風險。PR 標題、描述、建立、更新及自動轉交均排除在實作和驗收之外。不得自行合併到目標主分支、推送或發布。

## 1. 入口與授權

| 入口 | 責任 |
|---|---|
| VS Code Chat | 主持人取得需求與決策，透過終端呼叫相同 Python 控制器。不要再讓 Local 子代理同時修改同一 Task |
| Copilot CLI | 互動式主持人或命令列控制器。執行程序需要可識別的獨立 CLI、授權與可用模型。只有 VS Code shim 時不得宣稱已具備此能力 |
| Multica（未來） | Adapter 提供外部識別、查進度及回傳指定版本的答案。外部留言不能自動核准或授予 Git 權限 |

V2 的控制器以 Python 3.10+ 為基準。doctor、plan、validate 已可使用。run、status、resume、cancel 服務 M2 模擬帳本。git-lab、git-status、git-resume、cleanup 使用另一種識別碼的 M3 帳本。doctor 目前盤點 Git、Repo、工具路徑類型、鎖檔、根目錄腳本與磁碟。CLI 版本能力、可用模型、權限及程序回收尚未實測，明列為 unverified。

先核對 [Design Handoff v1](../../../design/skills/frontend-design-workflow/references/handoff.md) 的來源與同版核准。V2 要求建立可追溯的設計基準，不從聊天自動推定核准。計畫核准與執行授權分開保存。run 必須取得對應 repo、planHash、允許路徑、本機分支建立、Task commit、整合和清理的適用授權。沿用已給定的授權，缺少必要操作權限時停在可驗證的階段。

## 2. 角色與模型

| 角色 | 讀寫邊界與輸出 | 建議模型 |
|---|---|---|
| Frontend Implementation | 持有全局計畫，透過規劃 Skill 建立 Task，集中提問與回報。由 Engine 管理 Git | Opus 5.5 |
| Plan Validator（待建） | 新會話唯讀對照原始需求、程式和 Task，回報反例和來源 | Opus 5.5 |
| Implementer | 只寫本 Task 允許檔案，做目標測試。修復使用新 attempt | Sonnet 5.5 |
| Verifier | 在隔離副本對指定快照驗收，僅允許測試輸出 | Sonnet 5.5 |
| Reviewer | 唯讀檢查凍結差異及受影響呼叫者，回報可重現問題 | Opus 5.5 |
| 整合修復 | 先由主持人界定交互問題，交由 Implementer 執行限縮修復 | 跨模組問題可選 Opus 5.5 |

以上是模型偏好。互動模式可沿用審查流程的模型選擇方式，無人值守需預先解析各角色實際 ID。未授權的替代模型不得靜默啟用。記錄每次耗時、可用的用量、失敗類型和修復次數。缺少的計費資料標為未知。

## 3. 交換格式

[JSON Schema 2020-12](protocol.schema.json) 是欄位依據，四種根物件以 oneOf 區分，拒絕額外欄位。解析入口另須拒絕重複 JSON 鍵、錯誤訊息種類、無效編碼及超出配置大小的輸入。版本不支援時停止，不能自動降版。

| 根物件 | 產生者 | 必要語意 |
|---|---|---|
| plan | 主持人提出，控制器凍結 | [範例](plan.example.json) 使用虛構識別與摘要。design.digest 指向原始設計檔。baseSha 是核准起點，scope 是允許寫入的明確相對檔案清單 |
| packet | 控制器 | task 必須等於 plan 中指定項目，另按身分載入對應 AC、全域限制與核准證據。evidence 指向本次可用的唯讀證據包，包含 AC 原文與版本，缺檔不派工 |
| result | Worker | 原樣回傳 identity、最終快照、變更、檢查、證據與問題。由控制器核對實際結果。禁止把模型文字當作指令或可信路徑 |
| candidate | 整合者 | baseSha 為整合前的最新 I，taskHead 為已審查的 T，candidateSha 為實際測試的 M。checks 包含實際退出碼，失敗紀錄也要保存 |

對凍結的 UTF-8 檔案原始位元組取 SHA-256，保存小寫十六進位。planHash 存於外部帳本及派工身分，避免內容自我引用。planId + revision 唯一綁定一個 planHash。檔案移動不重算內容，內容改變必須另立 revision。Git SHA 使用該倉庫完整物件 ID。

identity 的 baseSha 是該次工作樹分岔點，可以晚於 Plan 基準。inputSnapshot 與 snapshot 對應由控制器產生的內容清單摘要，至少涵蓋基準、追蹤檔變更、刪除、新增、模式與連結目標。Worker 回傳的摘要由執行轉接層填入或核實。不能沿用其他工作樹或舊嘗試的證據。讀取者只解析自身預期的根物件。

## 4. Plan 到可執行任務

1. 以原始設計建立穩定的 AC 清單，逐項指定來源、可觀察結果、反例和已登錄的檢查 ID。對照同模組呼叫及後端支援。新接點優先打通最小可用路徑。
2. 每項 AC 由一個 Task 透過 owns 承擔最終驗收責任。其他參與項目列 contributesTo。純前置工作須能指向下游驗收，並有自己的測試。檢查 ID 只能解析成可信專案配置的操作。
3. baseline 提供已有契約。用 provides 建立唯一產生者索引，按 requires 版本導出依賴，再聯集 after。拒絕重複 ID、未知引用、多重產生者、自我依賴和循環。
4. 讀寫路徑以倉庫根目錄為基準，V2 初版不接受 glob、絕對路徑、上層跳脫或透過連結逃逸。檢查大小寫別名及目錄影響。共享邏輯資源另列 resources。兩項任務並行需要不存在寫寫、影響語意的讀寫或排他資源衝突。讀取新成果時要建立真正依賴，互斥仍不足以保證版本。
5. Python 校驗後由 Plan Validator 獨立查核，從原始需求重建覆蓋表，找出測試全部通過仍可能違反需求的案例。結果為 changes_needed、needs_evidence、needs_decision 或 ready_for_approval，綁定 planHash 和 repo 基準。只有最後一種可以送核准。

[拆解研究與反例](../PLAN_TO_TASK.zh-TW.md) 說明如何處理契約和重新規劃。舊版 task-brief 使用 Task 加數字標題，若轉出 Markdown 要保留穩定 ID 對照，不能以顯示順序識別工作。

## 5. 執行與狀態

控制器是唯一帳本寫入者。每個 Plan 的 control、artifacts、worktrees、integration 目錄各自分離，存於 checkout 外。以本機 SQLite 交易保存 runs、tasks、attempts、leases、events、candidates 的識別與狀態，檔案證據用摘要關聯。每個任務同時最多一個有效寫入租約。狀態變更以預期舊狀態及 attempt 比對後提交。跨機調度不共享本機 SQLite。

| 轉移 | 必要證據 |
|---|---|
| pending → ready | 所有前置 integrated 且成果仍可從當前整合版本取得，契約有效 |
| ready → running | 可用槽、無互斥、交易認領成功、工作樹及環境已核對 |
| running → verifying | 同版 DONE、實際變更在範圍內、指定測試有同快照證據。無變更要另行證明基準已滿足需求 |
| verifying → reviewing | 獨立驗收逐項通過，未改受測內容 |
| reviewing → approved | 必要審查完成且無待修項，控制器核對 Task commit tree 等於已驗證的工作內容 |
| approved → integrating | 進入序列佇列，重新核對 T、I、共同契約與授權 |
| integrating → integrated | 候選測試通過，整合分支已從 I 推進至 M，證據已保存 |
| 任一步驟 → blocked 或 quarantined | 缺決策、缺必要資料、歸屬不明、越界或程序無法確認已終止。先保留工作成果 |

每次 integrated 事件重新計算可行集合，依等待時間和穩定 ID 選擇。預設建議 2 個實作槽、1 個整合槽、模型總併發 3。安裝、全量建置與瀏覽器測試各限 1，可依資源調整。不得把 Worker 結束或單項 approved 視為可釋放下游。

每次嘗試使用獨立工作樹、安裝目錄和輸出目錄。控制器傳入明確 cwd 與最小環境。Git worktree 仍共用 refs，強制隔離需求依 [Worktree 規格](../WORKTREE_ISOLATION.zh-TW.md) 使用受限副本。未滿足隔離要求不得啟動。

## 6. 回報、修復與恢復

- NEEDS_CONTEXT 由主持人補可查證資料。BLOCKED 由主持人整理需決定的選項。DONE_WITH_CONCERNS 必須先處理疑慮。DONE 只代表可查證。程序異常、缺少唯一終態和解析錯誤由 Engine 記錄，不是模型狀態。
- 先核對身分和實際變更，再判讀狀態。舊結果只存檔，不更新現行任務。若需修復，以凍結的差異、必要證據與 findings 產生新嘗試。每項最多三輪修復，格式異常最多額外重派一次。重啟和切換模型不重置計數。
- 逾時或取消先停止派工，確認程序樹退出，再釋放資源。恢復時逐一核對租約、程序、工作樹、分支、輸出與帳本。不確定時隔離。重規劃用新舊圖聯集推導下游影響，未受影響的成果須有可追溯版本和仍適用的證據。
- [通訊協定研究](../WORKER_PROTOCOL.zh-TW.md) 說明角色上下文與回報分流。工具事件、程序結果及檢查證據由轉接層保存，敏感資料先遮蔽。

## 7. 整合與完成

單一佇列對 I、T 做合併預檢，在隔離環境建立父提交依序為 I、T 的候選 M。核對實際 parents、無越界變更、必跑檢查集合完整、全部為 M 的成功結果，且測試未改內容。先保存候選及推進意圖，再以預期舊值 I 保護分支更新。若 I 移動，重建重驗。更新後中斷則透過 M 和帳本比對復原，避免重複整合。整合失敗保留證據，分辨基準問題、單項問題與跨項交互作用，見[合併研究](../IMPLEMENTATION_ALGORITHMS.zh-TW.md)。

全部 integrated 後，針對最終 SHA 執行 finalChecks、完整驗收及實作整合審查。檢查若因環境無法執行，明列未驗證項，不得宣稱成功。報告包含計畫版本、基準與成果 SHA、Task 狀態、變更、驗收對照、測試執行結果、審查發現、未處理風險及證據路徑。到此停止。清理只適用於獲授權且已確認可回收的工作樹，未知 ignored 檔案必須保留。

## 8. 實作順序與驗收

| 里程碑 | 交付及退出條件 |
|---|---|
| M0 | 四種交換格式、虛構四任務範例、離線契約測試。執行 `uv run tests/test_implementation_v2.py` |
| M1 | doctor、plan、validate、只讀預覽。驗證來源、授權、真實路徑、圖和資源。無效輸入不建立工作樹 |
| M2 | 帳本、動態調度與假 Worker。測試並行容量、過期回報、重啟、重派與取消 |
| M3 | 暫存 Git 倉庫的候選整合、失敗復原、清理。注入更新前後中斷、衝突與未知檔案 |
| M4 | 真正的 CLI Worker 與兩端入口。在隔離的測試專案驗證 Windows 和 Ubuntu。確認沒有 PR 產物或外部呼叫，再評估 Multica |

M0 的測試用固定觀察值示範最小語意判定。它不取代正式的審查、權限、路徑或 Git 驗證，也沒有建立正式 Agent、資料庫或執行引擎。

### M4 目前的驗收範圍

[隔離實驗](CLI.zh-TW.md) 的三個角色使用獨立 Copilot CLI session。控制器綁定任務、嘗試、工作樹、基準、回報 nonce，驗收及審查另綁定 taskHead。模型只提供 HTML 片段或判定，控制器負責寫檔、檢查、提交與推進。CLI 內部實驗訊息使用 implementation-lab-v2，不作為正式 Plan 的 packet 或 result。

orders-lab 以實際 Git 基準產生 V2 Plan，使用 orders-lab-v2 內部訊息。四個設定任務共用正式圖驗證與本機調度，實作者可平行，驗收、審查與整合依序進行。每個 Task 與候選的 Node 檢查都綁定 SHA。最後針對完整頁面設定執行整合測試與一次獨立設定審查。此審查只涵蓋內建專案，不取代正式 Frontend Branch Review。

[source](SOURCE.zh-TW.md) 以獨立授權的檔案清單建立隔離副本，使用 implementation-source-v2 訊息。Worker 回傳限定路徑的完整檔案映射。控制器驗證差異、檢查與最終審查後輸出補丁。Plan 審查聲明由可信控制端負責，沒有自動套用或變更原專案。

source-resume 重新核對版本、授權、模型來源、租約與 Git 進度。未確認程序結束時停止接管。完成後輸出 deliveryStatus=ready 及 reviewHandoff。Branch Review 由獨立流程決定審查範圍、次數與模型，結果不改寫實作狀態。

Windows 的獨立 CLI 與本機固定回應端點可驗證調度、事件與 Git 整合。平台與模型驗收請依 [M4 驗收程序](ACCEPTANCE.zh-TW.md) 記錄。Multica 接口維持預留。

### 依 Task 選擇測試

`testStrategies` 提供建議與已授權檢查。進階檢查由 Policy 選用，沿用既有 Task、候選合併及最終驗收階段。恢復執行時核對檢查規則及腳本摘要。詳見[執行條件和範例](../../skills/incremental-implementation/references/implementation-v2.md#每個-task-的測試策略)。

### 選用 TDD 的執行契約

以既有 Task 的租約執行 Red 和 Green，Red 不建立整合候選。控制器只接受測試檔案，先在本次 fork 上驗證指定反例，再允許實作角色修改 Policy 限定的產品檔案。Red 證據記錄工作樹、基準、驗收 ID、測試、唯讀檔及 runner 摘要。既有修復額度不變。恢復後重新比對測試及唯讀輸入，若不一致便停止。完成的行為證據必須對上整合成功的嘗試、任務 SHA、候選 SHA 與最終 SHA。詳見 [Source](SOURCE.zh-TW.md)。
