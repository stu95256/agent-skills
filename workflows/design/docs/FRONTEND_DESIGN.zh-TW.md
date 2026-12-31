# Frontend Design 設計討論指南

適用於拿到 Figma 畫面、需要對照需求與既有元件、準備決定互動細節的階段。由一個 Agent 保留上下文並直接與你討論。跨平台共用 [frontend-design-workflow](../skills/frontend-design-workflow/SKILL.md)。

詳見[15 個專案的角色分工研究與原始檔](DESIGN_ROLE_RESEARCH.zh-TW.md)。

## 啟動

- **VS Code Chat** 從 Chat: Open Customizations 的 Plugins 安裝或重新載入建好的 `plugins/frontend`，在 Agent 清單選 **Frontend Design**。用工具選單確認已連線的 Figma 和指定資料來源，保留讀取技能與查詢所需工具。
- **Copilot CLI** 在本倉庫根目錄執行下方命令。從其他地方啟動時改用外掛絕對路徑。用 `/mcp` 確認 CLI 連線，用 `/model` 選模型。請分別確認兩端已授權並能讀到同一個節點。

```powershell
copilot --plugin-dir ./plugins/frontend --agent frontend-design
```

**權限**　各工作區的 MCP 名稱不同，Agent 省略 tools，會繼承主機可用工具。唯讀是行為指示，主機仍可能提供寫入能力。建議使用唯讀憑證、關閉修改與終端工具並保留個別核准。不要把憑證放進提示。只有設計網址時，先查該節點。

**模型建議**　一般看稿與逐題確認先選 Claude Sonnet 5.5。涉及多角色流程、跨文件衝突或例外狀態較多時，可選 Claude Opus 5.5。這是操作建議，未做速度或品質基準測試。使用目前平台的模型選單，沒有自動切換或固定模型 ID。跨會話時帶上最新交接資料與使用者確認紀錄。

## 可直接修改的開場

```text
請用繁中討論訂單清單的手機版篩選。Figma 節點為 <貼上含 node-id 的網址>。
允許查詢 <ADO 連線名稱> 的 Shop 專案 #42 及其直接關聯需求，
以及 <文件 MCP 名稱> 的 Shop API v2 訂單查詢規格。
先說明你讀到的流程與來源，再查證無結果、錯誤重試與清除條件。
每次問最影響使用者的一題，提供選項、推薦原因及取捨。先不要寫程式。
```

例如稿件只有一般清單，需求說可以取消篩選，API 文件沒有找到相符段落。Agent 應列出節點與需求編號，說明 API 尚未核對，再詢問無結果時要提供「清除篩選」還是展開篩選面板。你可以答「選 A，但清除後保留排序」。它會更新決策與驗收條件，再處理下一個缺口。若 API 讀取遭拒，不能推論 API 不支援排序。

## 後端 API 串接分析

畫面需要讀寫遠端資料時，Frontend Design 會先使用 [frontend-api-analysis](../skills/frontend-api-analysis/SKILL.md)。也可以直接要求「使用 frontend-api-analysis 分析訂單查詢」，只提供功能和目標專案。

```text
請分析訂單查詢的 API 串接。允許唯讀查詢目前工作區的 apps/shop、
packages/api-client，以及後端 MCP 的 Orders v2 規格和對應程式碼。
請以同模組的出貨清單為參考，找出專案目前如何傳遞篩選、排序、
分頁與處理錯誤。列出可沿用的檔案與函式、欄位對照、後端缺口和驗收方式。
遇到兩種慣例時，請說明哪一種適合這個畫面以及原因。
```

以下是虛構案例，實際路徑與行為以目標專案證據為準。

| 項目 | 分析結果 |
|---|---|
| 專案慣例 P1 | 出貨頁的 `useShipments` 呼叫共用 client。切換篩選時回到第一頁，保留排序 |
| 後端契約 B1 | 訂單查詢支援伺服器分頁，排序白名單只有建立時間與金額 |
| 設計缺口 F1 | Figma 另有「客戶名稱」排序按鈕。只排序目前這頁會造成跨頁順序錯誤 |
| 選項 A | 本版僅開放已支援的排序欄位，可沿用既有流程，需調整可點擊欄位 |
| 選項 B | 若客戶名稱排序為必備，請後端擴充白名單並確認排序規則，交付時間依賴後端 |
| 驗收 | 在第二頁清除篩選後回到第一頁，保留已支援的排序，舊請求回來時不能覆蓋新結果 |

交接 JSON 的 `apiIntegrations` 按操作記錄契約、專案慣例、欄位對照、資料更新與錯誤處理、證據編號及狀態。有 `unresolved` 的項目時只能停在 `needs_input`。既有接收端若使用舊版嚴格驗證器，需同步更新 Schema。實際來源是否匹配仍須由接收端核對。

## 選用獨立查核

一般看稿由 Frontend Design 自查。需要獨立驗證時，由主持人提供固定版號的 JSON 與去識別化證據。確認允許將這些資料送至所選 BYOK 端點。驗證程序不能存取專案、MCP 或其他工具，請在證據 JSON 物件中附上必要節錄。

在原始碼或 Ubuntu 封包根目錄執行下列命令。設定檔預設位於 `~/.copilot/providers.json`，也可用 `COPILOT_PROVIDERS_CONFIG` 指定受信任的絕對路徑。Linux 上限本人讀寫，請設為 `chmod 600`。選單透過 Copilot CLI 的 ACP 介面切換模型並讀取可用的 effort，不送出推論提示。選擇 `default` 時省略推理強度旗標。

```bash
dispatcher="$PWD/plugins/frontend/skills/frontend-design-workflow/scripts/design_dispatch.py"
python3 "$dispatcher" models --pick
# 依 selection 填入模型和 effort。validate 可能計費，未提供額外證據時省略 --evidence。
python3 "$dispatcher" validate --packet handoff.json --evidence excerpts.json \
  --model 'provider/id' --effort default
```

核對回傳的 `report.designId` 和 `report.revision`，僅重開受影響的決策。報告不能替代使用者核准。

## 暫停與接續

說「先暫停，請輸出交接 JSON」。在另一個平台選同一 Agent，貼回資料並說「請核對來源後從 Q2 繼續」。[範例](../skills/frontend-design-workflow/references/example.json)使用虛構資料。

| 狀態 | 下一步 |
|---|---|
| needs_input | 回答待決問題或補充來源。無人值守時回傳選項並結束本輪 |
| awaiting_approval | 檢查範圍、狀態、排除項與驗收條件，明確確認該版或提出修正 |
| approved | 完成設計討論。改動實質內容後提高版號並重新確認 |

[交接規則](../skills/frontend-design-workflow/references/handoff.md)與 [JSON Schema](../skills/frontend-design-workflow/references/handoff.schema.json) 定義兩個擴充點。

- **實作**　先由後續規劃流程把已確認的決策與驗收條件轉成結構化 V2 計畫，補上允許修改的檔案、外部 policy 與檢查方式，再交由 Ubuntu／獨立 Copilot CLI 的 `Frontend Implementation` 控制器產生隔離補丁。
- **Multica**　預留 externalRef 對應外部工作項目。未來接收答案時要核對 designId、revision 和題號。這版沒有建立、更新或派送任何 issue，也沒有註冊自動化。

## 比較與取捨

| 參考 | 採用方式 | 本流程的邊界 |
|---|---|---|
| [Figma Implement Design](https://github.com/figma/mcp-server-guide/blob/main/figma-power/steering/implement-design.md) 與 [MCP 工具](https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts/) | 節點上下文對照截圖，大型稿件先用 metadata 分段 | 停在設計釐清，產出的程式碼僅作參考 |
| [Superpowers brainstorming](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md) | 逐題探索需求、比較方案 | 先查指定來源，避免重問，無自動寫檔或提交 |
| [Spec Kit clarify](https://github.com/github/spec-kit/blob/main/templates/commands/clarify.md) | 依影響排序，提供推薦與選項，答案回填規格 | 不依賴其專案目錄，以版本化 JSON 跨平台接續 |
| [Awesome Copilot Planner](https://github.com/github/awesome-copilot/blob/main/agents/planner.agent.md) | 分離規劃角色，把可驗收行為留給後續計畫 | 設計階段不承諾技術方案 |
| [現有 frontend-design](../../../domains/frontend/skills/frontend-design/SKILL.md) 與 [design-system-patterns](../../../domains/frontend/skills/design-system-patterns/SKILL.md) | 新視覺方向或元件規則需要討論時參考 | 已有稿件優先核對來源，避免自行重設風格 |
| [Multica CLI skill](https://github.com/multica-ai/multica-cli/blob/main/skills/multica-cli/SKILL.md) | 參考工作項目與回覆模式 | 保留資料接口，不綁定 CLI 或帳號 |

平台依據可查 [VS Code Plugins](https://code.visualstudio.com/learn/agents/3-agent-plugins)、[工具控制](https://code.visualstudio.com/learn/agents/1-using-tools-with-agents)、[GitHub Agent 設定](https://docs.github.com/en/copilot/reference/custom-agents-configuration)、[CLI 指令](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)與[模型清單](https://docs.github.com/en/copilot/reference/ai-models/supported-models)。

## 兩端試跑

使用同一測試節點與唯讀專案，在兩個平台各跑一次。確認工具紀錄有指定節點及限定專案的查詢，且沒有寫入。停用文件 MCP 後確認缺口被標示，仍能討論 Figma。回答一題後暫停，跨平台接續，檢查不會重問既有決策。最後更換稿件版本，確認舊核准失效。
