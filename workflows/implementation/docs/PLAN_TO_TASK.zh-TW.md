# Plan → Task 生成與驗證研究

建議將產物分成核准基準、Task 清單、衍生的執行圖和驗證報告。Planner 提出拆解，Python 根據明示資料產生依賴與衝突，獨立 Plan Validator 對照原始證據找反例。只有同版的計畫、範圍、檢查與執行授權都齊備才交給[排程器](IMPLEMENTATION_ALGORITHMS.zh-TW.md)。本研究沒有接入正式執行流程。

## 研究依據

| 固定版本來源 | 觀察與本專案取捨 |
|---|---|
| [Spec Kit tasks](https://github.com/github/spec-kit/blob/571736d35db0f0611f2faf90bc0703f2eb632670/templates/commands/tasks.md#L66) | 讀取計畫、故事、資料模型與契約後按故事生成任務。採用使用者可驗收的切點，讓 API、元件等技術層成為必要時的子工作 |
| [Spec Kit analyze](https://github.com/github/spec-kit/blob/571736d35db0f0611f2faf90bc0703f2eb632670/templates/commands/analyze.md#L116) | 將需求、行為、任務對照與受限制欄位分開盤點。驗證員應從原始需求建立自己的清單，避免沿用 Planner 的遺漏 |
| [GSD Planner](https://github.com/open-gsd/gsd-core/blob/a6553810a5df934d7bf37b6e3c09c73bae7c2f76/agents/gsd-planner.md#L289) | 先讓一條最小真實路徑跨過受影響層。新 API 或未知架構優先打通，既有路徑有證據時可直接沿用 |
| [GSD Checker 隱性相依](https://github.com/open-gsd/gsd-core/blob/a6553810a5df934d7bf37b6e3c09c73bae7c2f76/agents/gsd-plan-checker.md#L249) 和 [需求縮減](https://github.com/open-gsd/gsd-core/blob/a6553810a5df934d7bf37b6e3c09c73bae7c2f76/agents/gsd-plan-checker.md#L452) | 同時檢查共享可變狀態和決策是否被弱化。上游檢查同批 Plan，本提案檢查任何可能同時執行的 Task |
| [Superpowers writing-plans](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/writing-plans/SKILL.md#L34) | 一個 Task 應值得單獨審查。若審查者無法合理接受其中一半而拒絕另一半，優先合併 |

## 1. 固定輸入，先建立驗收清單

- 讀取 [Design Handoff](../../design/skills/frontend-design-workflow/references/handoff.md) 及使用者確認紀錄。設計核准沒有授予工作樹、Commit 或合併權限。現有 example.json 是 needs_input，不能直接拿去派工。
- 固定 designId、design revision、planId、plan revision、plan hash、repo、base SHA 與允許修改範圍。設計中的 acceptance 目前是字串陣列。建立單獨的追蹤表，以來源定位、原文、決策 ID 和穩定 AC ID 保存。順序改變保留 ID，刪除的 ID 不重用。來源語意改變需重審。
- 每個需求分解成可反證的初始條件、動作、可觀察結果。把「清除篩選並保留排序」拆成清除、重設頁碼、保留排序欄位與方向等不同觀察。錯誤、權限、可及性及效能僅在適用時加入。保留排除項，禁止無聲擴充。
- 對照相同模組的實際呼叫、共用 client、DTO、cache key、路由、i18n、測試和 package scripts。記錄檔案、符號與版本。找不到後端證據的必要行為須回設計流程釐清。

## 2. 從驗收反推工作

1. 為每條驗收寫出能證明成功的操作及一個會失敗的反例。列出需要的 UI 入口、資料、轉換和外部效果。
2. 由入口順著專案既有呼叫路徑找缺少的連接。把現成契約登記為有來源的基準能力，避免重做。新增與變更的契約明確標版本。
3. 先按可展示的功能切分。對尚未證實的跨層接點先做可執行的最小功能，例如讓訂單頁用既有 client 取得第一頁並顯示資料。若本來就能查詢，引用現有測試即可，無需重做骨架。
4. 同一元件的型別、實作、測試與專用文案通常同組。兩項互相依賴且無法單獨建置時合併，或先引入向後相容的介面。多個消費者依賴的新契約才抽共用 Task。
5. 每一條 AC 指定一個最終驗收責任者，可有多位貢獻者。純技術前置 Task 要標明解鎖哪些 AC、提供什麼以及如何驗證，不能把前置測試計為使用者驗收完成。
6. 逐項產出可交給全新 Worker 的任務說明。缺少產品決策就列選項，缺少專案事實先查證。不能為了增加平行數而拆出不可驗收的工作。

### 示範任務與必要欄位

以下是虛構案例。實驗用短 ID，正式建議用穩定 ID 並另存顯示順序。測試名稱需由專案核對，不能直接執行模型產生的任意命令。

```yaml
id: T2
title: 清除訂單篩選後回到第一頁並保留排序
source: [D2, B1, P1]
owns: [AC2, AC3]
contributes_to: [AC5]
needs: [query.v1]
gives: [filters.v1]
after: []
reads: [orders/query.ts]
writes: [orders/filter.ts, orders/filter.test.ts]
resources:
  - {key: orders.queryState, mode: write}
checks:
  AC2: reset-page
  AC3: keep-sort
counterexample: 從第 3 頁依金額降冪清除條件後變成預設日期排序
out_of_scope: 修改後端與全域快取策略
```

| AC | 可觀察結果 | 負責 Task | 主要驗證 |
|---|---|---|---|
| AC1 | 訂單頁經實際 client 路徑載入第一頁 | T1 查詢骨架 | 核對 request 和畫面資料 |
| AC2 | 清除後回到第一頁 | T2 篩選 | 從非第一頁開始 |
| AC3 | 保留欄位和排序方向 | T2 篩選 | 使用非預設降冪 |
| AC4 | 舊回應不會覆寫新資料 | T3 回應順序 | 讓前一個請求最後完成 |
| AC5 | 真實按鈕觸發以上行為 | T4 頁面整合 | 由 UI 操作並檢查最後畫面及參數 |

## 3. 產生執行圖

- 以「契約名 + 版本」建立 producer 索引。需求由現有能力滿足，或加入 producer → consumer 邊。多個 producer、缺版本、未知 Task、自我依賴與循環都需處理。after 只補無法從契約推得的先後關係，應附理由。
- 對沒有彼此祖先關係的任務，檢查寫寫、寫讀及共享資源。不同目錄也可能共用 query key、路由名稱、翻譯鍵、登入狀態或測試租戶。由專案搜尋結果提出候選，再核對是否同一實體以及是否有寫入。
- 消費新產物就補依賴。僅共用測試帳號就分配資源或互斥。兩人都修改同一檔案要重劃責任或明定順序。互斥只能防同時使用，無法保證後做的分支讀到正確版本。
- 範例推得 T1 → {T2, T3} → T4。若 T2 和 T3 同時寫同一快取，暫停將它們視為獨立，先釐清責任再產出修正版。執行時用實際 diff 和契約再次核對，超出範圍時不可沿用舊驗證。

## 4. 驗證分工與回報

| 層級 | 驗證內容 | 失敗處理 |
|---|---|---|
| 結構 | 欄位、唯一識別、路徑範圍、前置引用、圖與驗收對照 | 回 Planner 修改 |
| 專案事實 | 檔案是否存在或標為新增、匯入者、腳本、契約版本、共用資源 | 缺證據時回查 |
| 獨立語意 | 反例、錯誤分支、跨層連接、範圍縮減、能否單獨驗收 | 具體缺陷回 Planner，產品歧義交使用者 |
| 執行與整合 | 真實修改、實際測試、候選整合、最終驗收 | 由既有實作及審查流程處理 |

**Planner 提示草案**

> 先列核准來源、排除項及專案參考點。逐條從可觀察結果回推所需產物。每項標出誰提供、誰使用、誰最終驗收。合併不能單獨驗證的步驟。列出尚無證據的假設及可能共用的資源。不要派工或修改程式。

**Plan Validator 提示草案**

> 先由原始設計與專案證據列出必要行為，再核對 Task。逐項嘗試構造「所有列出的檢查都通過，但使用者仍遇到錯誤」的反例。沿 UI、client、後端、回應和畫面追查連接，並檢查可並行任務對同一資源的讀寫。引用具體 AC、Task、檔案或缺失證據。不要替 Planner 改寫計畫或自行核准。

建議用獨立會話驗證，給它原始證據與同版任務清單，避免只看 Planner 的摘要。Planner 可先由 Implementation 主持人載入規劃 Skill。驗證是獨立責任，先試驗其效果再決定是否新增專用 Agent。既有 Design Validator 查設計封包，不能代表執行計畫已審查。

回報至少包含 planId、revision、plan_hash、base_sha、result、findings 和 missingEvidence。每條 finding 指定 Task、AC、嚴重度、位置、反例、處理者及重驗方式。例如「T2 自稱滿足 AC3，但只驗證頁碼。把排序改回預設值仍會通過，應補非預設欄位和方向的斷言」。狀態區分 changes_needed、needs_evidence、needs_decision、ready_for_approval。不同版本的報告不可混用。ready_for_approval 僅表示可送審。

## 5. 中途重規劃

1. 固定舊版任務與證據。記錄觸發原因，例如 API 排序欄位改版。新舊 Task ID 對照需保留拆分、合併、取消關係。
2. 比較驗收語意、契約、輸入、寫入範圍、測試和來源版本。變更者作為種子，在新舊兩張圖的聯集向下游傳播。舊邊也必須看，否則移除依賴時可能漏掉曾使用舊成果的工作。
3. 受影響的執行結果先隔離，舊 attempt 不得自動整合。已合併的成果保留歷史，逐項決定只需重驗、補修或另開相容性遷移。未受影響者仍要確認整合提交可達、前提未變及證據可追溯。
4. 只修正 T2 時先重查 T2、T4。改 T1 共用 query 契約則四項都需重查。若語意或授權範圍改變，回到相應的核准點。最後仍須整合驗證。

## 6. 與現有專案銜接

[task-brief](../../../domains/frontend/skills/subagent-driven-development/scripts/task-brief) 依 Markdown 的 Task 加數字標題擷取內容。建議用結構化資料作唯一來源，輸出相容的「### Task 2」標題，內文標穩定 ID T2，避免重新排序造成錯派。[現有帳本](../../../domains/frontend/skills/subagent-driven-development/SKILL.md) 以 plan_hash 和 current_task 追蹤。未來要額外保存 Task 內容摘要、獨立狀態、依賴版本及驗證證據，不能只從第一個未完成項目恢復。

## 7. 可重跑實驗

在倉庫根目錄執行 `python workflows/implementation/docs/plan-task-study.py`，使用 Python 3.10 以上標準庫。程式只使用記憶體內的虛構資料。

- 從四份任務宣告導出四條邊，核對 T2、T3 可共同就緒。12 組故意破壞資料的案例皆觸發預期錯誤，含漏驗收、錯誤驗證 ID、引用錯版契約、重複產出者、循環、讀寫重疊等。
- 兩個刻意保留的反例都通過結構檢查。T2 描述改成清掉排序卻仍宣稱覆蓋 AC3，T3 寫了未宣告的共享快取。這證明需另做語意審查，沒有量測真人或 Agent 找錯率。
- 另驗證刪邊後的影響範圍與共用祖先變更兩種情況。範例只測明示依賴、單一責任者、精確字串路徑及檢查識別碼。沒有從自然語言自動抽取需求、執行測試命令、讀取真實專案、處理 glob 或進行 Git 操作。案例通過率不可外推為正式系統準確率。
