# M4 驗收程序

驗收分為控制器、平台、互動入口與模型。分別記錄執行版本、作業系統、CLI 版本、測試結果、略過項目與證據位置。不得把固定回應端點的結果記成 Claude 推理，也不能把產生補丁記成分支核准。

## 離線與跨平台

從 agent-skills 原始碼根目錄執行。需 Python 3.11、requirements-dev.txt、Git、Node.js 22.23.2 或相容版本、獨立 GitHub Copilot CLI。套件準備可能連網。模型測試只使用暫存設定與 127.0.0.1。檢查器不建立遠端、PR、推送或發佈。若需證明整台主機沒有對外流量，另使用隔離網路環境和網路稽核。

```powershell
$cli = Read-Host '獨立 Copilot CLI 執行檔絕對路徑'
$env:M4_TEST_CLI = $cli
$env:M4_TEST_ORDERS_CLI = $cli
$env:M4_TEST_SOURCE_CLI = $cli
$env:PYTHONUTF8 = '1'
uv run --isolated --with-requirements requirements-dev.txt python tests/run_m4.py
```

Ubuntu 需先準備本機 Linux Docker 及有 npm 的可信 Node 映像，使用已存在的 RepoDigest。不要把任何真實憑證放進測試設定。

```bash
export M4_TEST_CLI="$(command -v copilot)"
export M4_TEST_SOURCE_CLI="$M4_TEST_CLI" M4_TEST_ORDERS_CLI="$M4_TEST_CLI"
export M4_DOCKER_IMAGE="$(docker image inspect node:22-bookworm-slim --format '{{index .RepoDigests 0}}')"
uv run --isolated --with-requirements requirements-dev.txt python tests/run_m4.py
```

[手動驗收工作流程](../../../../.github/workflows/implementation-m4.yml) 在 Windows 與 Ubuntu 分開執行。它不會隨 PR 或 push 啟動。執行前安裝指定版本的 CLI 和依賴，Ubuntu 預取測試映像。測試中若略過必要案例則整體失敗，Windows 排除 Linux Docker 實測。

## 驗收項目

| 範圍 | 應取得的證據 |
|---|---|
| Git 與平行 | T2、T3 同基準、獨立工作樹，修復使用新嘗試。更新前後中斷不重複合併 |
| 控制器 | 模型替換、錯誤 nonce、工具呼叫、回報歧義、越界檔案、授權改變及未知程序狀態都停止 |
| 真實 CLI | test_coordinator 由模型端確認角色指令已載入。test_real_binary 與 test_real_orders 核對獨立 session。test_real_source 產出補丁並驗證交接資料 |
| 專案檢查 | 既有 TS 與新增 JS、未提交檔案隔離、補丁摘要、原工作樹 git apply --check、故障後復原 |
| Linux Docker | test_real_package 執行真實 npm 成功與失敗，確認 .git 及未授權 .env 沒有被掛載 |
| 交付 | projectChecks 最終 SHA 與 integrationHead 相符。deliveryStatus 為 ready，reviewHandoff 的 source 與 target 可在隔離倉庫重現變更，未啟動 Branch Review |

## 互動與真實模型

在 VS Code Chat 和 Copilot CLI 分別選擇 frontend-implementation-v2。先試「執行離線訂單頁實驗，顯示每個 Task 的檢查與最終 SHA」。確認使用正確入口、simulation 為 true 且原專案未改動。另以授權的測試倉庫，依 [原始碼流程](SOURCE.zh-TW.md) 完成預檢、實作、交接資料及補丁核對。記錄實際工作階段識別，不保存憑證或非必要原始碼。不要把 CLI 非互動載入測試當成兩端互動驗收。

真實模型驗收需使用已允許傳送的測試資料及獨立認證。先執行 runtime --models，確認可用的 Sonnet、Opus 識別，核對 policy.models 和每個 session 的模型、用量及耗時。若缺少權限，將該項記為未驗證。不要自行替換模型。

## Multica 接口

保留外部識別與本機 root 的映射。未來轉接器可讀取 planHash、sourceBase、integrationHead、queue、projectChecks、deliveryStatus、patchSha256 與 reviewHandoff 的提交識別。不得轉傳原始碼、完整工作階段、憑證或本機路徑。外部狀態變更不能授權執行。M4 不會自動連接 Multica。
