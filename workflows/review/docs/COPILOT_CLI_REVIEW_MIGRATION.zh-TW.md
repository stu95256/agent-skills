# 將 Staged 與 Branch Review 完全遷移到 Copilot CLI

2026-12-29 · Python 已接手派工。兩套 Plugin 與 Ubuntu 傳輸包已重建。Ubuntu CLI 與 Multica 尚待[實機驗收](UBUNTU_REVIEW.zh-TW.md)。

**目標是讓 Ubuntu 在沒有 VS Code、VSIX 或桌面工作階段的環境中，單靠 Git、Python 3.10+ 與已完成認證的 Copilot CLI 執行兩種審查。** 移除自製 Review Dispatcher Extension 及其建置、設定與部署流程。只維護一條派工路徑，CLI 不可用時明確回報原因，沒有 Extension 備援。

## 目前架構

```text
VS Code Terminal / Ubuntu Terminal / Multica
  └─ Copilot CLI · Frontend Review / Backend Review
      ├─ staged-review-workflow → HEAD 與指定 checkout 的 Index
      └─ branch-review-workflow → merge base 至固定 source
          ↓ 共用 review_snapshot.py 與 review_evidence.py
      Quick → 直接審查 → recheck → 未獨立驗證的中文意見
      1 / 2 / 4 / 8 次 → review_dispatch.py models → review_packets.py run → 需要判讀時 resume
          ├─ 每個範圍依設定啟動獨立初審者
          └─ Security Reviewer（依領域路由占必要席位）
      collect → 根因與處置 → review_finalize.prepare
          └─ review_dispatch.py → Coverage / Claim Validators
      review_finalize.finalize → 快照重驗、用量、原始報告 → 主模型以繁體中文回覆
```

[封包操作](../skills/staged-review-workflow/references/batch-dispatch.md)保留 stage-v1 與結果協定。原本的 scheduler 測試改驗證 Python 的並行、間隔、有限重試、取消和程序樹。store 和 protocol 測試涵蓋外部路徑、原始回覆、身分、模型、重用與中斷鎖。工具選單、VS Code 啟動及模型下拉測試隨舊介面移除。兩套 Plugin 都從相同的 shared 原始碼建置。

依 [CLI 自訂角色載入順序](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)處理重名。Coordinator 掛載完整領域套件。每個 Worker 僅掛載包含一個已核對角色的暫存 Plugin，停用工具，以乾淨 HOME 與 COPILOT_HOME 啟動。Worker 一律使用私人靜態設定檔中的 BYOK 模型。實機需確認 Agent ID、工具限制及終端 JSONL 事件。GitHub 的 [Dynamic Workflows](https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/dynamic-workflows) 與 fleet 可另外安排工作，這裡只由 Python 依計畫決定席位及預算。

## Windows 離線交付紀錄

2026-12-29 使用 Python 3.11.15、Git 2.53.0.windows.2 與 PyYAML 6.0.3 建置及驗證。PyYAML 僅用於原始碼工具。兩個領域的本機來源檢查通過，沒有更新第三方 Skill。

| 檢查 | 結果 |
|---|---|
| `python scripts/build.py --plugin all`、`python scripts/validate.py --plugin all` | 通過。Frontend 47 個 Skill、10 個 Agent，Backend 22 個 Skill、4 個 Agent。 |
| `python -m unittest discover -v -s tests` 對應測試集 | 選模更新後共 124 項，分組執行。手動操作留下的 Python 快取觸發套件檢查，重建前端並重跑該模組 8 項後全部通過。 |
| 選模 | 本機 BYOK 清單檢查設定檔權限、取消、部分設定及跨階段選擇。使用模擬 BYOK 設定在實際終端機輸入 `2 1`，確認兩個角色取得不同 ID。 |
| `python tools/base64-transfer/transfer.py verify` | 568 個檔案通過。Windows PowerShell 再建置得到相同 Base64。 |
| 還原後的兩個領域 | 從外部工作目錄透過 Fake CLI 完成角色探測、Deep smoke、無 CLI 時拒絕派工。 |
| 四個盲測倉庫 | 用指定的領域路由測試指令鏈。a、d 使用 Deep，b、c 使用 Light。逐一驗證初審封包含指定版本且排除相反的工作目錄版本。未評分模型。 |

選模功能更新後的 tar.xz SHA-256 為 `104cccdcd4cd9be84b7caca52ea305a8bd1f440b40a6567297449af1b4544c82`。日後重建須以當次校驗檔為準。

**操作限制**　並行上限以一次階段執行為單位，各 run 不共用全機額度。Worker 用量以每個工作最後的完整嘗試歷史統計，重用結果只算一次。Validator 共用批次另計，Coordinator 的時間與費用須由外層補記。大型檔案、非 UTF-8 或二進位證據無法完整放入封包時，應保留缺口並按修復規則拆分或補證。真實環境已知可用的模型、JSONL 與隔離限制仍以第五階段驗收為準。

## 使用方式與責任

| 入口 | 預期行為 |
|---|---|
| Ubuntu 終端機 | 在 Copilot CLI 選定領域的 Review Agent，使用 `staged-review-workflow` 或 `branch-review-workflow`。先驗證這條最短路徑。 |
| Multica | 在執行任務的 Ubuntu 主機選用 Copilot，指定受審儲存庫、領域和 Git 範圍。與終端機共用同一份技能、派工程式和報告。 |
| VS Code Chat | 可透過終端機呼叫相同流程。審查不依賴 Chat 的模型、工具權杖、`runSubagent` 或任何 VSIX。 |

第一版涵蓋前、後端的兩個 review workflow 和共用角色。其他技能移除指向舊 Dispatcher 的操作指令。前端實作流程也會用到 Reviewer，保留其任務審查格式。SDD 和 Skill Creator 的通用委派機制另外評估。

### 一次 Deep 審查怎麼跑

1. **Coordinator** 確認領域、模式與 profile，執行一次 [快照擷取](../skills/staged-review-workflow/references/capture.md)。先核對路徑和變更範圍，再依前、後端規則挑選專業 Skill，記錄每個 Skill 對應的檔案與變更區塊。沒有變更就結束。
2. **Python** 依計畫產生各自的工作包。每個必審範圍安排兩位 Reviewer，兩人看同一份凍結證據，各自收到不同審查角度。領域規則、caller 和前後版本按需提供。
3. **Copilot CLI** 每個工作啟動一個全新程序與會話。兩位 Reviewer 互相看不到對方的結論。若一位檢查呼叫端相容性，另一位檢查錯誤路徑，兩位仍須各自覆蓋全部指定區塊。分拆工作、重試和 Validator 都不能補足第二席。
4. **Coordinator** 檢查所有回覆及失敗紀錄，按根因合併候選問題，保留每筆原始發現與捨棄理由。執行 `review_finalize.py prepare`，僅派出它列出的 coverage 與 claims 驗證工作。
5. **Python** 執行 `review_finalize.py finalize`，重驗快照、席位與驗證決策，產生保留英文初審欄位的原始報告。主模型只在回覆使用者時將敘述翻成台灣繁體中文，保留判定值、識別碼、程式碼與引文原文。缺一席、身分不符、必要驗證未完成或證據失效都會得到 `Incomplete`，已確認問題仍須列出。

### 沿用的審查規則

| Profile | 初審 | 獨立驗證 |
|---|---|---|
| Deep，預設 | 每個 Skill × 審查範圍兩席 | 所有覆蓋範圍與每個候選問題，包含捨棄及爭議項目 |
| 輕量，明確指定 `light` 或 `輕量` | 每個範圍一席，附檢查紀錄 | 高風險與拆分、替換範圍，以及每個候選問題 |
| Quick，明確指定 | 當前 Agent 直接檢查並重驗快照，不啟動子程序派工 | 不簽發正式 `Approve` |

**Branch 先上線。** Multica 必須提供實際 repo 路徑和來源分支或 commit，避免把任務工作目錄或臨時分支當作使用者的來源。保留 target 預設 `master`，固定 source、target 與 merge base。只查 merge base 到 source，忽略未提交修正。保留現行 target fetch 條件和新鮮度標示。

**Staged 綁定特定 checkout。** 只讀該 checkout 擷取當下的 HEAD 和 index，支援首次提交。回報前重新核對兩者。Multica 若要審查開發者的 index，必須在同一台主機、同一 checkout 的 `in_place` 模式執行。獨立 worktree 可以審查自己的 index。若要求的是別處的暫存區，回報 `Incomplete`，不可把本地空 index 當成原任務沒有變更。第一版不跨機傳輸暫存區。[Multica 專案資源](https://multica.ai/docs/project-resources) 與 [Git worktree](https://git-scm.com/docs/git-worktree)

## 實作順序與驗收

### 1. 固定現有協定，先建立離線測試

- [x] 將 [現有派工協定](../skills/staged-review-workflow/references/batch-dispatch.md) 的成功、部分失敗、取消、修復案例做成 Python 測試資料。保留 `review-stage-v1`、`review-stage-result-v1` 和 Reviewer 回覆格式。讓 [現有 finalizer](../skills/staged-review-workflow/scripts/review_finalize.py) 直接驗證，避免另建判定規則。
- [x] 先把 TypeScript 的 scheduler、store、protocol 行為測試轉成 Python 案例，保留原始輸出、雜湊、身分、重複派工防護和中斷紀錄。模型下拉選單與 VSIX 專屬測試隨 Extension 移除。
- [x] 在 `tests/` 建立可控制 stdout、stderr、結束碼和延遲的假 CLI。用 Python 執行測試替身，Windows 不需要安裝或登入 Copilot。正式執行不得自動切換到替身。

**驗收**　兩位合格 Reviewer 且驗證完成才可通過 Deep。刻意移除一份回覆、重播同一席、竄改快照或漏掉被捨棄的候選問題，皆須阻止通過。

### 2. 建立唯一的 CLI 派工入口

新增 `workflows/review/skills/staged-review-workflow/scripts/review_dispatch.py`，沿用既有打包機制供兩個模式使用。下列為內部介面，日常操作仍由 Skill 啟動。範例中 `bundle` 是解壓後的套件根目錄，`plan` 是 Coordinator 存放在外部證據庫的階段計畫絕對路徑。

```bash
plugin="$bundle/plugins/backend"
scripts="$plugin/skills/staged-review-workflow/scripts"
python3 "$scripts/review_dispatch.py" doctor --plugin-dir "$plugin"
python3 "$scripts/review_dispatch.py" models
python3 "$scripts/review_dispatch.py" run-stage --plugin-dir "$plugin" --plan "$plan"
```

- [x] `doctor` 預設只檢查實際執行檔、版本、必要旗標、Agent 檔案、角色對應及 Git／Python。列出 BYOK 模式和模型驗證狀態。另以 `--live` 對無敏感內容的測試資料驗證真實派工，清楚區分會消耗額度的操作。
- [x] `run-stage` 先驗證整份計畫與所有 prompt 雜湊，再依允許清單把邏輯角色對應到 CLI Agent ID。保留原始 `agentName` 供 finalizer 核對，另記錄實際要求的 CLI ID。只允許 Reviewer、Security Reviewer 和 Review Validator。
- [x] 透過 Python subprocess 直接傳入引數與 UTF-8 stdin。使用 `--plugin-dir`、`--agent`、`--model`、`--no-ask-user` 和 `--output-format=json`。stdin 模式不再傳 `-p`。不用 shell 拼接、不延續既有工作階段，也不讓 `/fleet` 自行改變席位數。[程式化輸入](https://docs.github.com/en/copilot/how-tos/copilot-cli/automate-copilot-cli/run-cli-programmatically) · [CLI 參數](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference)
- [x] 工作目錄與證據庫放在受審 repo 和 Git 目錄外。各工作只取得自己的凍結資料與指定規則。限制可用工具，停用不必要的指令、寫入、shell、MCP 與再次委派。禁止全面自動授權。主要審查席位可透過唯讀 snapshot MCP 查詢凍結版本。仍缺必要證據時由 Coordinator 補齊再送審。
- [x] 初審與驗證可分別指定模型，使用 BYOK 設定中的 `provider/id`，移除 VS Code 供應商字串。記錄要求模型與可觀測到的實際模型，無資料時註明未知。指定模型不可用時明確報錯。
- [x] 互動審查由頂層 Coordinator 顯示上次設定，確認沿用或逐項修改。透過本機 Copilot ACP 取得 BYOK 模型和各模型的 effort 選項。選擇隨本輪計畫傳至初審和驗證，不依賴跨終端機變數。只有 Coordinator 可用 `ask_user`，Worker 維持停用工具。CLI 也可透過 `models --pick` 在終端機選擇。
- [x] 保留每次嘗試的 CLI 事件、診斷、結束碼和時間。從 JSONL 依實測事件格式取出唯一完整最終回覆，另存為協定的 `raw`，再產生 `normalized`。進度、工具輸出和最後一行都不能直接當作審查結果。缺失、截斷或歧義都要報錯。只回傳小型 manifest 參照。
- [x] 支援並行上限、啟動間隔、逾時、取消程序群組和有限重試。建議初始值為同時 2 個工作、每次 10 分鐘、每個工作預設最多重試 2 次。可在模型設定中調整執行失敗與回覆格式錯誤共用的重試次數。無法確認程序已結束時保留鎖並記為 `unknown`。
- [x] 同一 run 的成功結果僅在工作身分、原始 prompt、角色、契約、模型和規則版本一致時重用。修復不得重設預算或降級，沿用 [修復規則](../skills/staged-review-workflow/references/recovery.md)。證據目錄限執行帳號存取，不保存憑證或完整環境變數。

**驗收**　從離線測試與 Ubuntu 真實輸出各走過一遍 `run-stage → prepare → validation → finalize`。程序成功退出只代表呼叫完成，最終狀態依報告的 `verdict` 判讀。

### 3. 切換 Agent、Skill 與打包規則

- [x] 調整 `workflows/review/agents/`、`workflows/review/core/`、兩個 workflow 的入口、參考文件、模板及 `domains/*/overlays/`。移除 Review 專屬的 `target: vscode`、工具 ID、模型字串及舊版安裝要求。兩個入口都呼叫同一份 Python 程式。
- [x] 兩份 `domains/*/plugin.config.json` 移除 `requiredExtension`。調整 `tools/skillkit/cli.py` 的連結改寫、Agent 欄位、工具與角色驗證。保留 `plugin.json`、`skills/` 和 `com.github.copilot/agents/`，以 CLI 支援的格式產生角色。測試兩領域同時存在、重名角色、共用 Reviewer 及兩模式模板覆蓋順序。[CLI Plugin 規格](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)
- [x] 以受信任的絕對路徑定位套件，禁止從受審 repo 猜測執行腳本。對同名 Agent 做來源檢查，角色無法確定時停止派工。Multica 的 Skill 注入路徑可能因重名而變，入口只定位已部署的完整領域套件，不依賴其他 Skill 剛好在隔壁。Azure 比對缺少可用工具時按現行規則記錄略過。[CLI Agent 載入順序](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) · [Multica Provider 與 Skill 注入](https://multica.ai/docs/providers)
- [x] 調整 `tests/test_skillkit.py`、`tests/test_vscode_conversion.py` 及領域測試，檢查產物可獨立執行。只編輯來源並重建 `plugins/frontend/` 和 `plugins/backend/`。

**驗收**　只複製建置產物到另一個含空白及中文的路徑，從任意工作目錄都能辨識正確領域、角色、規則、腳本和模板。缺少依賴時指出檔案與原因。

### 4. 刪除 Extension 與舊發行內容

- [x] 移除 `extensions/review-dispatcher/` 整個目錄，清除 CI 中為它設定的 Node、npm 與測試工作，改跑 Python 派工測試。同步修正 README、領域使用指南、安裝說明、共用 instructions 和其他仍導向 Dispatcher 的入口。
- [x] 修改 `tools/base64-transfer/build-transfer.ps1` 和還原文件，只傳輸可獨立執行的 `plugins/`，附 Ubuntu 操作說明與版本資料。重新產生 `transfer.txt` 和校驗檔，解碼後驗證實際封裝內容。另區分完整原始碼所含的測試與評估工具。
- [x] CI 檢查兩份產物、現行設定、使用說明及傳輸包。不得再依賴 VSIX、`requiredExtension`、`reviewDispatcher.*` 或自製派工工具。歷史研究與遷移紀錄可說明舊做法。移除 Extension 不影響其他專案或使用者已安裝的軟體。

**驗收**　乾淨環境不含舊目錄仍能建置、驗證、測試與還原。測試中讓 CLI 不在 PATH 內，確認正式派工明確失敗，絕不改走舊工具或自動切成 Quick。

### 5. Ubuntu 與 Multica 實機驗收

- [x] [Ubuntu 繁中部署與驗收](UBUNTU_REVIEW.zh-TW.md)提供環境設定、還原、最小模型探測、完整 Deep smoke 與 Multica 操作程序。
- [x] 以 Windows PowerShell 重建 Base64 套件。使用 Git Bash 在含中文與空白的路徑解碼、校驗 SHA-256、解開 tar.xz 並逐一驗證檔案。兩套還原後的 Plugin 透過 Fake CLI 完成角色探測與初審、驗證和中文報告。刻意清除 PATH 後兩者均回報 `Incomplete`。
- [ ] 以 Ubuntu 的實際 CLI、帳號及可用模型測試資料格式、角色來源、工具限制和程序清理。
- [ ] 在 Multica daemon 帳號的真實環境驗收背景派工及 Worktree 邊界。
- [ ] 以真實模型比較盲測品質與用量。執行 `python3 scripts/review_eval.py --compare deep.json light.json quick.json`，依[評估方法](REVIEW_EVALUATION.md)分別記錄時間、費用與第二席貢獻。

**離線與實機界線**　[GitHub CLI 參考](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference)保證 JSONL 輸出。不可推定每個版本都會輸出與 [SDK 事件](https://docs.github.com/en/copilot/how-tos/copilot-sdk/features/streaming-events)及[用量欄位](https://docs.github.com/en/copilot/how-tos/copilot-sdk/features/usage-and-billing)相同的內容。現有解析器要求終端 `result` 具有 sessionId、exitCode，且只有一份完整的 assistant.message。若只有串流片段，需與同一隔離工作階段的完整事件檔逐字相符。實機不符時保留診斷、回報未完成，再依實測樣本擴充解析和離線測試。不得以最後一行、退出碼或模型自報推定成功。

**獨立審查後修正**　新階段必須有快照、完整席位身分、角度及範圍。結案會鎖定 run，依序核對所有階段，過期草稿不能略過新失敗。修復保留原有安全角色與部分完成的有效候選。兩種事件來源的模型必須一致，用量不重複計入。Git 遠端網址與 fetch 診斷不寫入分支快照，BYOK 暫存檔置於證據庫外。

首次取得 Ubuntu 執行環境即可先做 CLI 探測，將去識別化的事件格式帶回第 2 步。先用合成資料驗證兩位 Reviewer 各自收到不同的測試標記，回覆包含正確的工作身分，且沒有讀取另一席的資料。再測試真實審查流程。若終端機可用但 Multica 阻止啟動子程序，單獨記錄為 Multica 整合未通過，保留已驗證的 CLI 結果。

| 測試 | 通過條件 |
|---|---|
| 選擇模型 | 在相同 Worker 帳號比對 `models` 與 BYOK 設定。確認未設定時能共用或分開選擇、部分設定時僅問缺項、完整設定時核對本機清單、Quick 略過選模。取消或無人值守且缺設定時不得派工。 |
| 版本及身分 | 記錄 `copilot --version`、可用旗標、BYOK 設定路徑與模型。驗證終端機與 Multica daemon 使用的路徑和帳號。確認由 Copilot 啟動 Python，再由 Python 啟動兩個獨立 CLI 工作時不會卡住等輸入。 |
| Branch | 前、後端各跑一次 Deep。加入工作目錄修正，仍能發現已提交的缺陷。拒絕錯誤的 repo、遺失的 ref 和缺少的 merge base。 |
| Staged | 同一檔案同時有 staged 與 unstaged 變更，只報 staged 問題。審查中更換 index 必須 `Incomplete`。另外驗證首次提交與獨立 worktree。 |
| 輕量與 Quick | 確認輕量高風險範圍觸發驗證，Quick 不啟動額外 Reviewer，也不給正式核准。 |
| 品質與成本 | 用 [四個盲測案例](REVIEW_EVALUATION.md) 檢查兩個已知缺陷、兩個無缺陷對照與 Skill 選擇。逐輪記錄誤報、漏報、未完成、耗時、重試、各階段 token 與可取得的費用，缺值保留未知。 |
| Multica | 用還原後的套件重跑 Branch Deep 與本機 Staged。確認背景重派不重複計入席位、執行紀錄可追溯、中文報告與終端機遵守同一套判定。 |

**完成標準**　離線測試、Ubuntu CLI 和 Multica 分開記錄結果。只有三者都驗收後，才標示遷移完成。沒有真實 CLI 的環境可先完成程式、建置和離線測試，不能據此宣稱模型已實際執行或 token 已降低。
