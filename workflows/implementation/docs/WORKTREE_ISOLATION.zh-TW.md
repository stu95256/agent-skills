# Worktree 環境與 Worker 隔離研究

接續 [Task 生成](PLAN_TO_TASK.zh-TW.md) 和 [平行調度](IMPLEMENTATION_ALGORITHMS.zh-TW.md)。這是執行引擎設計提案，未改既有 Agent 的工具權限。

## 結論與選型

| 情況 | 工作區與權限 |
|---|---|
| 已信任的專案，需要避免兩名實作者同時改同一份檔案 | 每個執行嘗試一個 linked worktree，獨立程序與工作目錄。可事後核對 diff，無法保證不越界 |
| 需要強制隔離、執行未審核的腳本或載入不可信依賴 | 在受限制的系統環境提供獨立 checkout 或乾淨快照，只提供任務需要的資料與寫入區。不要掛載主倉庫共用 Git 目錄、使用者家目錄或其他 Worker 資料。由可信程序收回並檢查差異 |
| 機器缺少要求的隔離能力 | 回報 blocked。降低並行數可解決容量問題，不能解決權限問題 |

[Git worktree](https://git-scm.com/docs/git-worktree) 隔離工作檔、HEAD 與 index，仍共享多數 refs 及預設倉庫設定。[Copilot CLI 安全說明](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli) 指出 shell 的路徑檢查採啟發式判斷。cwd、工具允許清單及 Task 的 write_scope 都不能單獨提供 OS 級隔離。控制器應掌握建分支、提交、整合與清理。這項分工在同帳號環境是行為約定。

## 實驗與限制

在 Git 2.53.0.windows.2、Python 3.11 的 Windows 環境，執行 `python workflows/implementation/docs/worktree-isolation-study.py`。腳本只在新建暫存目錄建立測試倉庫、分支和模擬程序。使用虛構內容、獨立 Git 設定與最小環境，無連網。共 19 項檢查通過，包括刻意重現的風險。

| 實測 | 對引擎的要求 |
|---|---|
| 從固定 SHA 建立的 A、B 不帶主目錄未提交修改、被忽略的 .env.local 或 node_modules | 輸入必須可重建。缺必要設定時明確阻塞，不能默認複製主目錄 |
| 中文及空白路徑可用。同一分支重複 checkout 遭拒。兩程序修改同名檔案和 staging 互不污染 | 為每次嘗試配置短且唯一的分支、路徑。命令用參數陣列，禁止強制重用 |
| git config --local 與分支 refs 共享，兩份編輯各自提交後 merge-tree 偵測衝突 | Worker 禁止修改共享 config、refs 或執行全域清理。保留候選整合驗證 |
| 一般刪除拒絕 tracked 髒檔與已鎖定工作樹，但乾淨狀態下會刪掉 ignored 檔。移除後分支仍存在 | 盤點 ignored 與未追蹤檔，保留未知項目。分支移除是另一個決策 |
| 兩個暫存硬連結就地寫入會互相影響 | 不能將目錄分開當成套件檔案獨立的充分證據 |
| wait 超時後程序仍活著。殺掉模擬父程序後，子程序仍寫入 late 標記 | 不能以父 PID 消失判定釋放資源。未確認整棵程序樹結束前禁止重派或移除工作樹 |

硬連結是檔案系統實驗，沒有實裝 pnpm 套件。子程序實驗刻意只終止父程序，沒有測試 Job Object、systemd 或既有回收函式。未執行真實 Copilot、Ubuntu、Multica 或企業憑證流程。缺少硬連結支援時腳本會標記 SKIP。

## 可重建的前端環境

1. 從鎖定版本的 packageManager、lockfile、workspace root 與 CI 腳本決定 Node、套件管理器和安裝參數。有多份相衝突的鎖檔時先確認目標子專案。記錄版本、平台、架構、lockfile 摘要與必要設定摘要，排除敏感值。
2. 每個工作樹獨立建立 node_modules、建置輸出、Vite cache、測試暫存與報告。[npm ci](https://docs.npmjs.com/cli/npm-ci/) 會清理既有安裝，不能把 node_modules 指向別人的工作區。pnpm 依本機版本確認 frozen-lockfile 及離線能力，只有套件齊全才能離線安裝。[pnpm 的連結結構](https://pnpm.io/symlinked-node-modules-structure) 可能共用底層內容。需要可寫依賴或隔離時使用獨立複本或獨立 store。快取是否可共享須看信任邊界與工具行為。
3. 套件安裝與生命週期腳本交給受控的準備階段，沿用專案明確允許的步驟。更新 lockfile、生成型別與升版集中給一個 Task。依賴改版後使舊環境失效，重新準備受影響的工作樹。
4. 預設不複製 .env、.npmrc、SSH 金鑰或憑證快取。以白名單提供合成測試設定。套件下載、模型認證、業務 API 分開配置權限。避免將秘密寫進指令、模型上下文、進度資料及報告。若 Worker 可任意執行同帳號程式，單靠環境變數過濾不足以隔離秘密。
5. [VS Code worktree 設定](https://code.visualstudio.com/docs/agents/run/worktrees) 可以處理忽略項目。由引擎建立工作樹時不要再讓 IDE 建第二層。Windows 建議工作根目錄選本機短路徑，避開雲端同步資料夾。先核對可用磁碟和最長路徑。Ubuntu 同樣採用獨立根目錄。

## 程序與資源

沿用 [Review CLI 的程序管理經驗](../../review/skills/staged-review-workflow/scripts/review_copilot.py)。現有 _stop 在 Windows 使用 taskkill /T，Unix 使用程序群組。實作工作可能額外啟動測試、瀏覽器或開發伺服器，需要更完整的存活證據。

| 平台 | 建議與限制 |
|---|---|
| Windows | 由啟動器在 Worker 開始派生程序前加入 [Job Object](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)，確認關閉最後 handle 時的終止策略及 breakaway 行為。受既有 Job 限制時先探測可用性 |
| Ubuntu | 優先使用可管理的 systemd unit 及 [KillMode=control-group](https://www.freedesktop.org/software/systemd/man/252/systemd.kill.html)。無 systemd 時用新 session 和程序群組，明示脫離群組的限制 |
| 共用 | 以 [subprocess](https://docs.python.org/3/library/subprocess.html) 的參數陣列和明確 cwd 啟動，持續消化 stdout、stderr 並限制保存量。區分無輸出、心跳遺失、總逾時和使用者取消。先要求正常結束，再按期限終止所屬程序，最後確認資源釋放 |

從 2 個實作槽、1 個整合槽開始試跑，測量峰值記憶體再增加。安裝、Build、瀏覽器及模型請求各自限流，避免每個 Vitest 重複占滿 CPU。為每個服務配置獨立 port、測試資料、帳號和 browser profile。優先由服務綁定可用連接埠後回報實際值。PID 必須搭配程序建立時間、attempt ID 及持有的程序控制代碼，避免誤殺重用 PID 的程序。

## 復原及清理協定

- 控制器在工作樹外保存 plan、task、attempt、base SHA、工作樹真實路徑、分支、受管程序識別、預期輸出與到期時間。先原子認領再啟動。舊 attempt 的遲到結果不能更新新嘗試。
- 重啟時核對紀錄、git worktree list --porcelain -z、程序和 refs。程序仍存活就恢復監控或標示待接管。狀態不明就隔離，禁止直接啟動第二份。明確失敗才從有效基準建立新的 attempt。
- 先確定程序樹停止、驗證證據移出、成果已整合且有可追溯提交。核對工作樹屬於本次建立的根目錄及同一 Git common dir，拒絕主工作樹、路徑逸出、根目錄替換、未知連結或他人鎖定。
- 以 git status --porcelain=v1 -z --untracked-files=all --ignored 盤點，搭配不跟隨連結的檔案清單。Git 可能只列忽略目錄本身。只允許可重建且確定屬於該次執行的輸出，未知檔案必須保留工作樹並回報。清理前再核對一次。
- 由控制器執行一般 git worktree remove，不自動 force、全域 prune、reset 或 clean。保留分支直到另行確認可回收，未合併、失敗和需要人工處理的成果都保留。

## 下一階段驗收

驗證 Windows 與 Ubuntu 的程序樹回收、磁碟不足、安裝中斷、連接埠衝突、重新啟動時持有舊租約、CLI 輸出中斷和未知 ignored 檔案保護。先用假 Worker 驗證控制器，再接獨立 Copilot CLI。本機 PATH 目前解析到 VS Code shim，不能據此宣稱已驗證獨立 CLI。
