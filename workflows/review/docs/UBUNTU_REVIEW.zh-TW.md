# Ubuntu 部署與實機驗收

使用專用的一般帳號，先在 Ubuntu 終端機驗證，再讓 Multica 在同一台主機執行。建議先上線 Branch。每個環境都要記下日期、帳號、可執行檔路徑與版本、兩個領域套件的版本和外層 SHA-256。首次操作用合成專案，確定資料能交給選定的模型供應商後才送真實程式碼。

| 步驟 | 模型請求 | 成功能證明什麼 |
|---|---|---|
| 還原、Git 快照、`doctor` | 無 | 檔案完整、工具及角色存在，必要選項可辨識 |
| `models` | 缺設定時查目錄，不發推論提示 | 可列出候選 ID，權限與額度仍須實測 |
| `doctor --live` | 四次合成探測 | 各角色可回傳自己的識別碼與挑戰值 |
| `review_packets.py smoke --live` | Deep 初審與驗證，關閉重試 | 真實 CLI 能否走完協定與報告流程 |
| 兩領域、三模式、四個盲測案例及背景重跑 | 依任務而定 | 發現率、誤報、穩定性、成本及背景整合 |

離線測試不能證明授權、角色載入、模型品質或成本。下列實機項目要在自己的帳號與 Runtime 上逐項驗收。`run-stage`、互動提問和 Multica 實際任務也可能計費。

## 1. 環境及還原

Review 要求 Python 3.10+，建議使用 Git 2.39+ 作為驗收基準。請準備支援硬連結、可限制帳號權限且位於受審 checkout 與 Git 目錄之外的本機磁碟。Review 只用 Python 標準函式庫。下載及解包另用下列系統工具。

```bash
sudo apt-get update
sudo apt-get install -y python3 git ca-certificates curl coreutils tar xz-utils
python3 -c 'import sys; print(sys.version); assert sys.version_info >= (3, 10)'
git --version
```

在只有同版本 `transfer.txt` 與 `agent-skills.tar.xz.sha256.txt` 的目錄開啟 Bash。先從可信來源確認校驗值。每次解壓使用新目錄，以免混用不同版本。

```bash
set -euo pipefail
umask 077
mkdir -p "$HOME/.local/share"
dest=$(mktemp -d "$HOME/.local/share/review.XXXXXXXX")
tr -d '\r' < transfer.txt | base64 --decode > "$dest/agent-skills.tar.xz"
tr -d '\r' < agent-skills.tar.xz.sha256.txt | (cd "$dest" && sha256sum --check --strict -)
tar -xJf "$dest/agent-skills.tar.xz" -C "$dest" --no-same-owner
bundle="$dest/agent-skills"
(cd "$bundle" && sha256sum --check --strict --quiet SHA256SUMS && cat VERSION.json)
printf 'bundle=%q\n' "$bundle"
```

記下 `bundle` 的絕對路徑。若已取得完整原始碼且已建置，則把 `bundle` 設為含 `plugins/` 的專案根目錄。不要把套件部署在受審 repo 內或從任務內容指定的任意來源載入指令碼。

## 2. 安裝 CLI 並確認登入及模型

依 [GitHub 官方安裝方式](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli)，省略 `VERSION` 即下載最新版。以執行任務的帳號檢閱安裝腳本後安裝。

```bash
installer=$(mktemp)
curl -fsSL https://gh.io/copilot-install -o "$installer"
cat "$installer"
```

```bash
env -u VERSION PREFIX="$HOME/.local" bash "$installer"
export PATH="$HOME/.local/bin:$PATH"
command -v copilot
copilot --version
copilot --help
copilot login --device-code
copilot
```

在互動介面輸入 `/model` 查詢帳號可用的模型，確認完整 ID 後離開。若有 Sonnet 5.5 權限可優先測試。不要根據顯示名稱推測識別碼，也不要使用 `auto` 做固定模型比較。CLI 與 Multica 上層的選模不會替獨立的 Python 工作設定模型。

**獨立工作使用隔離的 HOME 與 COPILOT_HOME。** 互動登入成功仍可能無法派工。建議依 [GitHub 認證說明](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli) 為背景工作提供 `COPILOT_GITHUB_TOKEN`。使用個人帳號持有、具 Copilot Requests 權限的 fine-grained PAT，確認組織政策允許。CLI 環境變數認證優先序為 `COPILOT_GITHUB_TOKEN`、`GH_TOKEN`、`GITHUB_TOKEN`。清除不打算使用的憑證及供應商設定。不要在指令列、任務、日誌或 evidence 中貼出金鑰。可在未啟用指令追蹤的互動 Bash 輸入一次。

```bash
set +x
read -r -s -p 'Copilot token: ' COPILOT_GITHUB_TOKEN
printf '\n'
export COPILOT_GITHUB_TOKEN
```

**BYOK 為選用功能。** 改依 [自訂模型文件](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-llm-models) 與 `copilot help providers` 在執行帳號的私人目錄準備靜態 JSON。只使用已確認的供應商、模型和端點，禁止把金鑰寫進任務、計畫或 repo。Worker 不自動繼承主程序的 `~/.copilot/providers.json`。明確啟用後，選單只列出檔案內符合限制的 `provider/id`，不連線查詢供應商。

```bash
export REVIEW_BYOK=1
export COPILOT_PROVIDERS_CONFIG="$HOME/.config/agent-skills/providers.json"
chmod 600 "$COPILOT_PROVIDERS_CONFIG"
```

設定檔限本人擁有、非符號連結，位於 `$HOME/.copilot/` 或 `$HOME/.config/agent-skills/` 之下，且在受審 repo 之外。只提供指定模型需要的靜態欄位，不使用自訂命令。端點必須使用 HTTPS，只有本機回送位址可用 HTTP。URL 不含帳密、查詢參數或片段。BYOK Worker 只取得指定供應商及模型的暫存設定，不攜帶 GitHub token。供應商可直接接收提示與程式碼，計費到供應商核對。GitHub 託管和 BYOK 須分開探測，確認回報的模型 ID。切回 GitHub 前移除上述 BYOK 設定並重新選擇可用模型。

## 3. 選擇領域與驗證角色

以下示範 Backend。改成 `domain=frontend` 後重新執行整段，再個別驗證兩個領域。一次只掛載對應的完整 Plugin。

```bash
domain=backend
export REVIEW_PLUGIN_DIR="$bundle/plugins/$domain"
scripts="$REVIEW_PLUGIN_DIR/skills/staged-review-workflow/scripts"
dispatch="$scripts/review_dispatch.py"
coordinator="$domain-review"
python3 "$dispatch" doctor --plugin-dir "$REVIEW_PLUGIN_DIR"
```

檢查 `ok`、`executable`、`copilot`、`git`、`python`、`domain` 和 `agents`。離線的 `login`、`model_access` 仍為 `unknown`。確認 `plugin.json`、`com.github.copilot/agents/`、兩個 `skills/*-review-workflow/SKILL.md` 和腳本均來自同一個已驗證套件。

| 領域 | Coordinator | Reviewer | Security Reviewer | Validator |
|---|---|---|---|---|
| 前端 | `frontend-review` | `frontend-reviewer` | `frontend-security-reviewer` | `frontend-review-validator` |
| 後端 | `backend-review` | `backend-reviewer` | `backend-security-reviewer` | `backend-review-validator` |

[自訂 Agent 的載入順序](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) 中，個人、專案及附加根目錄的同名角色可能先於 [Plugin](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) 生效。Coordinator 也要檢查來源，若有同名設定，先換用乾淨帳號與工作目錄。不要從未知專案載入 hooks、加入任意根目錄或全面開放工具。Worker 只掛載自己的一個角色，使用凍結的材料和規則。

### 互動選模與背景設定

日常使用可直接跳到第 4 節啟動 Coordinator。執行 Staged 或 Branch 的 Deep、輕量審查時，若有變更且缺少模型設定，Coordinator 會先列出候選 ID。支援 `ask_user` 的介面可用選單，其他互動介面以編號作答。

- 兩者皆未設時，選一個模型供初審與驗證共用，或分開指定兩個。若清單以文字顯示，回覆 `2` 代表共用第 2 項，`2 1` 代表初審選第 2 項、驗證選第 1 項。
- 已設 `REVIEW_MODEL` 或 `REVIEW_VALIDATOR_MODEL` 時，僅詢問缺少的角色。兩者齊全時略過查詢。Quick 不派工，一律略過。
- 在 Skill 內選擇只適用本輪，結果隨 `routes.json` 的 `models.primary`、`models.validator` 傳入初審和驗證封包。下一輪想重新選，請在啟動 Coordinator 前執行 `unset REVIEW_MODEL REVIEW_VALIDATOR_MODEL`。無人值守時請預設兩者，缺值時回報 `Incomplete`，不等待輸入。

也可先手動查清單。程式依照 [Copilot SDK 的模型查詢](https://docs.github.com/en/copilot/how-tos/copilot-sdk/troubleshooting/compatibility) 使用 [CLI 的 stdio 介面](https://github.com/github/copilot-sdk/blob/main/python/copilot/client.py) 呼叫 `models.list`。它只查目錄，不建立審查工作、不傳送程式碼。顯示的候選已排除政策明示停用或未設定、工具專用及自動路由選項。請在 Ubuntu 對照同一帳號的 [`/model`](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/choose-a-model) 和實際探測。若 CLI 版本不支援該介面，請以 `/model` 核對 ID 後直接設定兩個變數。

```bash
python3 "$dispatch" models
```

下列 Bash 範例在互動終端機選好後保留於目前 Shell，適用於實機探測或希望多輪共用時。按 Enter 可取消。也可手動匯出 `REVIEW_MODEL` 並設 `export REVIEW_VALIDATOR_MODEL="$REVIEW_MODEL"`。

```bash
if ids=$(python3 "$dispatch" models --pick); then
  read -r REVIEW_MODEL REVIEW_VALIDATOR_MODEL <<< "$ids"
  export REVIEW_MODEL REVIEW_VALIDATOR_MODEL
fi
```

### 確認模型可用

**下列兩條命令都需要已設定的兩個模型，會送出真實模型請求，請分開執行。**

```bash
python3 "$dispatch" doctor --plugin-dir "$REVIEW_PLUGIN_DIR" --live
```

兩席 Reviewer 使用不同的 nonce，再測 Security Reviewer 與 Validator。核對 `checks` 四筆 `ok`、`requested`、`actual`、`usage`、`error`。成功代表這次探測通過，未觀測到的實際模型與用量仍未知。接著用短期測試 repo 跑完整 Deep。

```bash
python3 "$scripts/review_packets.py" smoke --plugin-dir "$REVIEW_PLUGIN_DIR" --live
```

腳本在尚未建立第一個 commit 的暫存 repo 放入已 staged 的 `answer.py` 及一份相衝的未提交修改。保留輸出中的 `store`、`manifest.path`、`report.path` 與 `metrics`。檢閱報告時核對同一快照、兩個 Reviewer 身分、不同角度與獨立 Session、Coverage 驗證、候選問題對應的 Claim 驗證，以及中文報告的 `verdict`。只有 CLI 成功退出或回覆空清單都不能表示審查通過。缺必要證據、角色、席位或驗證要得到 `Incomplete`。

## 4. 審查實際 repo

先從任務提供的絕對路徑核對 checkout。`git rev-parse --show-toplevel` 可解析子目錄。任務指定的原始 checkout 必須另有可信來源可供比對。勿把受審路徑加入 PATH。

```bash
read -r -p 'Repository path: ' requested_repo
repo=$(git -C "$requested_repo" rev-parse --show-toplevel)
git -C "$repo" rev-parse --absolute-git-dir
git -C "$repo" rev-parse --path-format=absolute --git-path index
printf 'repo=%s\nplugin=%s\n' "$repo" "$REVIEW_PLUGIN_DIR"
```

在套件外的乾淨目錄啟動 Coordinator。以互動方式核准需要的唯讀操作與受信任的 Python 指令。將上面輸出的實際 repo、Plugin 絕對路徑和目標分支提供給 Agent。

```bash
control=$(mktemp -d)
(cd "$control" && copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent "$coordinator")
```

範例請求，可用於終端機、VS Code Chat 的終端機或 Multica 任務。先以實際值替換括號內容。

> 使用 [完整 Plugin 路徑] 的 Backend Review，對 [repo 根目錄] 執行 branch review，source 為 [feature 分支或 commit]，target 為 master，遠端為 [已確認的 remote]。使用 Deep，回報固定的三個 commit、target 新鮮度、選用的 Skill、證據庫位置與中文報告。不要修改受審程式碼。
>
> 使用 [完整 Plugin 路徑] 的 Frontend Review，在 [原 checkout 根目錄] 執行 staged review。先比對 Git 目錄與 Index，若 checkout 不符，回報 Incomplete。

- **Branch** 預設 source 為目前具名分支，target 為 `master`。背景任務與 detached HEAD 明確給出 source。已知遠端且允許連線的共享目標分支按流程 fetch，失敗不可假裝已更新。未 fetch 標示 `unverified`，明確釘選的 commit 或 tag 標示 `deliberately-pinned`。核對 source、target、唯一 merge base，只評估 merge base 到 source 的貢獻。測試時在可拋棄副本中留下未提交的修正，確認報告仍能指出已提交的問題。不得 checkout、merge 或 push。
- **Staged** 只看指定 checkout 的 Index。用同檔 staged 缺陷、unstaged 修正與 untracked 檔測試。再測尚無首次 commit 的 repo。在可拋棄副本的審查期間從另一終端機改動 Index，原報告須為 `Incomplete`。只有工作目錄變動不使快照失效。
- **Profile** 預設 Deep，每個必要 Skill × 範圍兩席，每席完整覆蓋。明確說 `light` 或「輕量」改為一席，檢查紀錄仍必填，高風險、拆分或替換範圍仍驗證 Coverage。兩者所有候選都驗證，包括捨棄、爭議與合併項目。明確說 `Quick` 時由單人直接審查並重驗快照，標明未經獨立驗證，不派工、不核准。

若要單獨排查快照，可在終端機執行下列無模型測試。這裡使用本機 refs，不 fetch。每次正式審查仍應由 Coordinator 自行捕捉一次。

```bash
store=$(mktemp -d)
python3 "$scripts/review_snapshot.py" staged --expected-checkout "$repo" --repo "$repo" --store "$store" > "$store/capture.json"
snapshot=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["snapshot"]["id"])' < "$store/capture.json")
python3 "$scripts/review_snapshot.py" view --repo "$repo" --store "$store" --snapshot "$snapshot"
python3 "$scripts/review_snapshot.py" recheck --repo "$repo" --store "$store" --snapshot "$snapshot"
```

Branch 測試請在第一條 Python 命令把 `staged` 換成 `branch --source <ref> --target <ref>`。如需驗證不一致情形，在 `recheck` 前手動改變測試 repo 的 Index。Staged 必須得到 `valid: false` 和非零結束碼。

## 5. 派工設定與紀錄

一般由 Coordinator 按套件內的 `skills/staged-review-workflow/references/batch-dispatch.md` 執行。要調整一個尚未啟動的階段，先確認 `plan` 是同一個私人證據庫內的絕對路徑，再使用以下命令。不要和 Coordinator 重複啟動同一階段。

```bash
python3 "$dispatch" run-stage --plugin-dir "$REVIEW_PLUGIN_DIR" --plan "$plan" \
  --max-concurrency 2 --launch-interval 0 --timeout 600 --max-retries 2
```

上例為初始值。間隔和每次逾時以秒計，重試次數不含首次。限流時先降低並行、拉長間隔。模型可由 `--model` 明確覆寫整個階段，兩類工作需要不同模型時分別配置 `REVIEW_MODEL`、`REVIEW_VALIDATOR_MODEL`。更改模型或 prompt 會影響結果重用。不要提高重試預算來掩蓋登入、格式或模型錯誤。

每次工作使用新的程序與 Session，明確設定 `--sync-session=off` 停用歷程同步，透過 stdin 送入 prompt。依 [GitHub 程式化介面](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference) 設定 `--agent`、`--model`、`--plugin-dir`、`--no-ask-user` 與 `--output-format=json`，搭配 `--no-custom-instructions`、工具限制與關閉 MCP。Worker 設定 `tools: []`，另用 `--available-tools` 限制可見工具、`--deny-tool` 拒絕讀寫與執行權限。單獨使用 `--excluded-tools` 需列舉所有要移除的工具，升級後還可能漏掉新工具。驗收時核對事件和工具紀錄，不能有再次委派、讀取其他席位、執行 shell 或寫入受審程式碼。`/fleet` 與 Dynamic Workflows 不負責本流程的工作數或重試。不要將 Dynamic Workflows 的 `workflow.result` 當成一般 CLI Worker 回覆。

請以專用帳號設定私人 `TMPDIR`，位於受審專案、Git 目錄與證據庫之外。程序正常結束會清除 `review-worker-*` 暫存目錄。若主機當機或強制終止，確認相關程序均已結束後，檢查並清理該次工作留下的暫存設定。BYOK 設定可能含金鑰，切勿封裝、同步或傳出。鎖與證據庫應另外保留，以供核對未結束的工作。

在證據庫查看 `dispatch/<runId>/stages/<stageId>/manifest.json`，按 `jobs[].result.path` 找到每次嘗試的模型、時間、回傳狀態和事件參照。原始回覆、診斷與快照可能含受審程式碼，保留在權限受限的本機目錄。對外只提供去識別化結果。

## 6. Multica 背景驗收

1. 用實際執行背景任務的使用者先完成以上終端機驗收。依 [Multica CLI 文件](https://multica.ai/docs/cli) 安裝與登入。初次設定可執行下列命令。已有設定的主機直接查狀態，SSH 無瀏覽器可用 `multica setup --remote`。

   ```bash
   curl -fsSL https://raw.githubusercontent.com/multica-ai/multica/main/scripts/install.sh | bash
   multica setup
   multica daemon status --output json
   multica runtime list
   ```

2. 在 [Daemon 與 Runtimes](https://multica.ai/docs/daemon-runtimes) 確認目標主機的 GitHub Copilot CLI Runtime 已上線。[安裝與偵測規則](https://multica.ai/docs/install-agent-runtime) 列出的 Copilot 最低版本為 1.0.0，本專案仍以實際 `doctor` 能力檢查為準。讓 daemon 的 PATH 找得到相同的 `copilot`、`python3`、`git`。更新環境後，待沒有執行中的任務再用啟動該 daemon 的帳號與 profile 執行 `multica daemon restart`。檢查 `multica daemon logs --follow`，不要貼出機密。
3. 建立前、後端兩個 Multica Agent，選定該 Runtime。依領域設定絕對 `REVIEW_PLUGIN_DIR`、`REVIEW_MODEL`、`REVIEW_VALIDATOR_MODEL`。讓執行主機透過受控的機密設定提供必要認證。不要假定登入 Shell 的變數會被自動啟動服務繼承。Multica 上的 Agent 自訂環境變數會存放於伺服器，敏感值須遵循組織政策。
4. 依 [Skills 指南](https://multica.ai/docs/skills) 綁定領域專屬的短入口 Skill，或將下列入口寫入 Agent instructions。請將領域及路徑替換成固定值。僅授權已檢閱的入口及腳本。不要把整份證據或機密放入 Skill。

   > 從受信任的 REVIEW_PLUGIN_DIR 讀取 com.github.copilot/agents/backend-review.agent.md，依其指示擔任 Coordinator，使用相同套件中的 staged 或 branch Review Skill 和 Python 腳本。先確認任務指定的 repo 與範圍，回報所用的絕對套件路徑。若無法執行腳本、核對來源或取得必要證據，回報 Incomplete。只交由 Python 按計畫派工，不額外啟動 Reviewer。

   [Provider 對照表](https://multica.ai/docs/providers) 列出 Copilot 的注入位置為 `.github/skills/`。同名時注入目錄可能改名。檢查 Run 的 Context receipt，可確認是否寫入，實際使用仍須核對執行紀錄。不要從注入目錄猜相鄰 Skill 或假設 Multica 會傳遞 `--plugin-dir`。Copilot 目前沒有 Multica 代管 MCP。Azure DevOps 描述比對缺工具時明確略過。
5. 第一個背景任務只執行 `doctor`，回報可執行檔路徑與非機密版本。確認後另派 `doctor --live` 與 `smoke --live`，測試由背景 Copilot 呼叫 Python，Python 再啟動獨立 Copilot 工作，沒有權限彈窗或互動等待。若受阻，單獨標記 Multica 未通過。不要授予全權解決。
6. **Branch 優先**。依 [Project resources](https://multica.ai/docs/project-resources) 指定 repo，提供明確的 source 與 target。任務目錄可能含多個 checkout。不要直接用目前目錄或臨時 agent 分支。比對終端機和背景工作的三個固定 SHA、審查席位、報告與消耗量。重派時保留原始 run ID、證據庫與階段紀錄。
7. **Staged 必須對到正確的 Index**。審查開發者原有的暫存區時，選擇同機、同 daemon 綁定的 Local directory 與 Direct（`in_place`）。比對 repo 根目錄、Git 目錄及 Index 絕對路徑。獨立 worktree 僅能審查自己的 Index。原始 checkout 不可得時回報 `Incomplete`，即使本地 Index 是空的也一樣。第一版不跨機搬移未提交的 Index。

## 7. 成本與品質紀錄

在 [CLI 命令參考](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) 查看 `/usage` 與 AI Credits 適用帳號。Coordinator 的統計只涵蓋自己的會話。子程序、修復和失敗嘗試按唯一身分分別計一次，不要重算重用結果。輸入、輸出與快取 token 分欄，快取數不可直接再加到輸入。無法觀測時填 `null`，不得用文字長度或假資料補值。費用以帳號或供應商實測為準。

每個 `attempts[]` 可核對 `sessionId`、`model`、`actualModel`、`duration_seconds` 及 `usage` 下的 `input_tokens`、`output_tokens`、`cached_tokens`、`ai_credits` 和 `nano_aiu`。請以實機事件檢查欄位支援度，勿將倍率或 `nano_aiu` 自行換算成 AI Credits。

取得完整原始碼後在其根目錄執行 `python3 scripts/review_eval.py --create all`，依 `workflows/review/docs/REVIEW_EVALUATION.md` 盲測，裁定後再執行 `python3 scripts/review_eval.py --score <結果.json>`。只將個別測試 repo、領域及範圍交給全新 Coordinator。固定模型、推理預算及範圍，依序比較 Deep、Light、Quick。每輪記錄以下項目。

- 盲測案例、Skill Routing 命中、已知缺陷命中、誤報、漏報、未完成比例與總耗時。
- 每席與每個 Skill 的實測用量、重試、候選數、合併重複、Validator 否決與確認數。全程可測且有確認問題時才計算每個有效問題的 token 成本。
- 將只由第二席提出且獨立驗證為真、第一席未發現的根因另外計數。無缺陷對照組也要核對誤報。

## 8. 異常處理

| 現象 | 處理 |
|---|---|
| 雜湊或校驗表不符 | 停止執行，重新取得同版文字檔並還原到新目錄。 |
| CLI、必要旗標或 Agent 找不到 | 查 `command -v copilot`、版本、`--help`、Plugin 絕對路徑及同名來源。只找到 VS Code shim 不算可用。 |
| 登入成功但 Worker 仍失敗 | 查背景帳號、隔離環境可用的 token、模型權限、BYOK 端點和代理設定。不要紀錄 token 或整份環境變數。 |
| 工具被禁止或缺少證據 | 由 Coordinator 補齊凍結的內容再依修復規則處理。不可改讀工作目錄或降級。 |
| JSONL 格式不符、回覆截斷 | 保留 CLI 版本及去識別化事件樣本，確認完整回覆、Session、用量與正常結束的格式，再更新解析器和對應離線測試。 |
| 程序取消、逾時或狀態未知 | 查看階段紀錄與外部程序。若無法證明舊工作已結束，保留鎖，禁止刪鎖後直接重派。 |
| Branch 找不到共同祖先或 Staged 路徑不符 | 確認指定的 checkout、refs、歷史完整性與網路政策，缺必要證據時維持 `Incomplete`。 |
