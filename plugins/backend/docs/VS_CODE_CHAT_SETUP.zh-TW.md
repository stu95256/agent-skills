# 從 VS Code Chat 使用 Copilot CLI 審查

Staged 與 Branch Review 在終端機執行同一套 Python 程式。選擇 VS Code Chat 的模型只會設定目前的對話。執行審查的主機另需 Git、Python 3.10+、已認證的獨立 Copilot CLI，以及可用的初審和驗證模型。Windows 的 VS Code shim 無法證明這些條件。若使用 Remote SSH，請在 Ubuntu 的終端機確認執行帳號、PATH 及受審 checkout。

## 選擇領域套件

先在原始碼根目錄建置，或使用已校驗及還原的完整套件。請勿只複製單一 Skill，也不要把同一套角色另裝到個人目錄。

```bash
python3 -m pip install -r requirements-dev.txt
python3 scripts/build.py --plugin all
python3 scripts/validate.py --plugin all
```

在 VS Code 選定使用環境，用 **Chat: Install Plugin from Source** 選擇 `plugins/frontend` 或 `plugins/backend`，再到 **Chat: Open Customizations** 查看來源。兩者有同名技能，單一審查工作只載入需要的領域。請確認安裝來源受信任，避免工作區或個人角色遮蔽預期的 Agent ID。詳見 [VS Code Agent Plugins](https://code.visualstudio.com/docs/agent-customization/agent-plugins) 與 [Copilot CLI Agent 來源順序](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-agents-reference)。

## 從終端機啟動

以下範例適用 Ubuntu Bash。請替換已部署套件的絕對路徑，並以實機 `/model` 可用的模型 ID 設定兩個角色。確認兩者都可用後再執行正式審查。

```bash
domain=frontend  # 後端改成 backend
export REVIEW_PLUGIN_DIR="/opt/agent-skills/plugins/$domain"
export REVIEW_MODEL="claude-sonnet-5.5"
export REVIEW_VALIDATOR_MODEL="$REVIEW_MODEL"
dispatcher="$REVIEW_PLUGIN_DIR/skills/staged-review-workflow/scripts/review_dispatch.py"
python3 "$dispatcher" doctor --plugin-dir "$REVIEW_PLUGIN_DIR"
```

預設 `doctor` 僅檢查本機版本、必要旗標、角色與資源。以下 `--live` 命令會消耗額度，使用獨立測試資料核對兩個一般初審席位、一個安全席位及一個驗證席位的回覆身分。通過仍需實測審查品質。

```bash
python3 "$dispatcher" doctor --plugin-dir "$REVIEW_PLUGIN_DIR" --live
```

請在可信任的目錄啟動 Coordinator，提供受審儲存庫的絕對路徑。以下命令啟動真正的模型工作，請留意額度及終端機權限。

```bash
copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent "${domain}-review" --model "$REVIEW_MODEL"
```

在新會話擇一輸入，或在 VS Code Chat 選取 **Frontend Review** 或 **Backend Review**，要求透過終端機執行相同流程。新終端機和背景工作未必繼承手動匯出的變數，請先核對上述三項設定。遇到同名角色或無法確認套件來源時，停止並排除衝突。

- `請對 /srv/repos/app 做 branch review，source feature/login，target master。`
- `請對 /srv/repos/app 這個 checkout 做 staged review，只看它的 Git index。`
- `請對 /srv/repos/app 做輕量 branch review，source topic，target main。`
- `請對 /srv/repos/app 做 Quick staged review。`

Deep 預設每個必要技能與範圍兩席。僅明確指定 `light` 或「輕量」才使用一席。兩者都用 [Python 派工協定](../skills/staged-review-workflow/references/batch-dispatch.md) 啟動各自獨立的 CLI，缺少必要能力或證據時回報 `Incomplete`。Quick 由目前 Agent 直接審查與重檢快照，標示未經獨立驗證，不簽發正式核准。選用的 Azure 比對缺少 MCP 時註明略過。

## 其他前端工作流程

**Frontend Implementation** 與 **VS Code Skill Creator** 仍使用 VS Code Local 的具名委派。兩者各自保持頂層執行，透過 `agent/runSubagent` 傳送 `agentName`、`description` 和完整 `prompt`，無須開放巢狀委派。共用的 Frontend Reviewer 接受實作任務的報告格式。請從 [前端使用指南](https://github.com/stu95256/agent-skills/blob/main/domains/frontend/docs/AGENT_USAGE_GUIDE.zh-TW.md) 取得範例。

依 [VS Code Custom Agents](https://code.visualstudio.com/docs/agent-customization/custom-agents)，Local 已棄用，預計 2027 年 2 月移除。若該選項不可用，這兩套既有委派流程仍待另行移植。可用 **Chat: Manage Language Models** 設定支援工具呼叫的 BYOK 提供者，並在新會話檢查是否確實載入具名角色。VS Code 的帳號、BYOK 設定和工具權限不會自動配置獨立 CLI。參閱 [VS Code 模型設定](https://code.visualstudio.com/docs/agent-customization/language-models) 與[相容性說明](../skills/staged-review-workflow/references/vscode-copilot-compatibility.md)。
