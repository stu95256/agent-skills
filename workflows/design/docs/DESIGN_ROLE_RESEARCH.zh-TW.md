# 前端設計工作流研究與角色決策

研究日 2026-12-29。選取前面列出的 15 個上游專案，共 37 份原始檔。以下連結固定到查閱的 Git commit 與關鍵行。這是靜態原始碼分析，沒有執行上游腳本或安裝第三方 Agent。採用的是設計原則，沒有匯入上游 Prompt。本文的決策適用於現有前端專案、Figma、指定 MCP 與後端串接。

## 決策

保留 **Frontend Design** 作為唯一主持討論的 Agent。需要獨立查核時，由 [BYOK 驗證流程](FRONTEND_DESIGN.zh-TW.md#選用獨立查核) 在新會話啟動 **Frontend Design Validator**。一般看稿只需一個會話。API 分析抽成可獨立呼叫的 **frontend-api-analysis** Skill。Figma 讀稿、跨來源檢索與提問是同一條決策鏈，放在 **frontend-design-workflow** 裡。沿用現有視覺與元件技能。

判斷順序如下。需要隔離原結論、不同工具權限或獨立責任，且能從有限輸入交付可檢查成果時，才設 Agent。跨任務可單獨完成、有自己的輸入與結果時設 Skill。只在主流程內有意義的步驟留在工作流。需要確定性判斷的格式和狀態交給 Schema。外部寫入保留給另行授權的轉接程式。

| 候選職責 | 分配 | 原因與重新評估條件 |
|---|---|---|
| 設計主持、需求澄清、缺口排序 | Frontend Design + frontend-design-workflow | 持有同一份使用者決策，避免不同角色對同一題各自提問 |
| Figma Analyst、MCP Researcher | 主流程的讀取步驟 | 操作相依且沿用已授權的來源。若日後需要隔離專案權限並能提供獨立的來源清單，再拆查證 Agent |
| UI/UX Designer | 主流程的狀態檢查，必要時參考 frontend-design、design-system-patterns | 同一畫面和設計系統即可判斷。視覺方向未定才討論新風格 |
| Frontend Architect、Backend API Analyst | frontend-api-analysis | 先對照同一條 UI → client → 後端 → UI 的資料路徑。拆兩人容易各自假設版本。若後端只能在另一權限域讀取，再拆後端查證 |
| Design Validator | 選用的獨立 Agent | 用新會話、受限工具和原始證據找反例。只回報缺口，不調整設計或代表使用者核准 |
| 交接、Multica、實作計畫 | 既有交接契約和未來轉接程式 | 對外同步、執行與核准需要不同授權。避免讓查證流程本身產生副作用 |

## 候選逐項比較

### 設計與讀稿

| 專案及原始檔 | Prompt、資料或調度機制 | 對本專案的取捨 |
|---|---|---|
| UI UX Pro Max [查詢路由](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/c5bf3c9af7498dd38ffc0cf74b3c244208d42ea6/.claude/skills/ui-ux-pro-max/SKILL.md#L49) [搜尋器](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/c5bf3c9af7498dd38ffc0cf74b3c244208d42ea6/.claude/skills/ui-ux-pro-max/scripts/design_system.py#L609) [規則表](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/c5bf3c9af7498dd38ffc0cf74b3c244208d42ea6/.claude/skills/ui-ux-pro-max/data/ux-guidelines.csv#L1) | 系統方向走 design-system，單一元件走 domain。Python 依類別查多個領域並選規則。CSV 有平台、嚴重度、正反做法 | 採用單一問題定向查證。現有專案優先找同模組實例，不加入通用風格推薦器或執行腳本 |
| Anthropic [frontend-design](https://github.com/anthropics/skills/blob/719bc4d770751e89b8937629f83a2f87bcdef070/skills/frontend-design/SKILL.md#L36) | 從產品主題建立方向，再對照 brief 反省常見預設與視覺選擇 | 新方向才做風格探索。已有 Figma 的缺口不能用創作文案填成產品事實 |
| Impeccable [入口](https://github.com/pbakaus/impeccable/blob/98b3a9d307d5e2477bac5fba66b557c8728bf3ad/.github/skills/impeccable/SKILL.md#L20) [critique](https://github.com/pbakaus/impeccable/blob/98b3a9d307d5e2477bac5fba66b557c8728bf3ad/.github/skills/impeccable/reference/critique.md#L56) | 入口依模式讀 playbook，批評流程區分設計評估和瀏覽器證據，記錄位置、嚴重度、影響 | 採用具體位置與影響。靜態稿無法證明鍵盤操作或 API 行為，缺實測就標明 |
| Vercel [Web介面準則](https://github.com/vercel-labs/agent-skills/blob/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/web-design-guidelines/SKILL.md#L14) | 從封裝的 references/command.md 取得規則，按程式位置輸出問題 | 適合既有實作的局部查核。未實作的畫面以節點和驗收條件取代程式行號 |
| Figma [讀稿](https://github.com/figma/mcp-server-guide/blob/e72fb1f3551281c6e044c1fc6fcdb7e70317ff1e/figma-power/steering/implement-design.md#L38) [Code-Connect](https://github.com/figma/mcp-server-guide/blob/e72fb1f3551281c6e044c1fc6fcdb7e70317ff1e/skills/figma-code-connect/SKILL.md#L48) | 按 fileKey 與 nodeId 取上下文，大稿先 metadata 分段，再核對截圖。Code Connect 分辨已發布元件與尚無映射的元件 | 已有映射可作為元件搜尋起點。沒有映射仍須搜尋專案，不建立模板、不發布 |

### 討論、規格與恢復

| 專案及原始檔 | Prompt、資料或調度機制 | 對本專案的取捨 |
|---|---|---|
| BMAD [UX](https://github.com/bmad-code-org/BMAD-METHOD/blob/2047f07bc848a1f92fa28790237092cf3d260427/skills/method/bmad-agent-ux-designer/SKILL.md#L44) [架構](https://github.com/bmad-code-org/BMAD-METHOD/blob/2047f07bc848a1f92fa28790237092cf3d260427/skills/method/bmad-agent-architect/SKILL.md#L35) [Party](https://github.com/bmad-code-org/BMAD-METHOD/blob/2047f07bc848a1f92fa28790237092cf3d260427/skills/core-tools/bmad-party-mode/SKILL.md#L49) | UX 與架構角色按工單層級挑選模板，交給共同引擎。Party 有 session、subagent 和 agent-team 三種模式，能力不足時降級 | 同一會話可切換觀察角度。不能把角色扮演當成獨立查核。只在需要第二份判斷時切新會話 |
| OpenSpec [schema](https://github.com/Fission-AI/OpenSpec/blob/7c853de78c51fc31a2728296f38eae754b9798d5/schemas/spec-driven/schema.yaml#L161) [依賴圖](https://github.com/Fission-AI/OpenSpec/blob/7c853de78c51fc31a2728296f38eae754b9798d5/src/core/artifact-graph/graph.ts#L144) [命令](https://github.com/Fission-AI/OpenSpec/blob/7c853de78c51fc31a2728296f38eae754b9798d5/src/commands/workflow/instructions.ts#L184) | proposal 後 specs 與 design 都可進行，tasks 依賴兩者。程式用完成集合逐一檢查 requires，命令會辨識阻塞 | 將「設計選定」與「API 證實」分開。只選了 UX 選項不代表技術依賴已滿足 |
| Spec Kit [clarify](https://github.com/github/spec-kit/blob/571736d35db0f0611f2faf90bc0703f2eb632670/templates/commands/clarify.md#L129) [spec](https://github.com/github/spec-kit/blob/571736d35db0f0611f2faf90bc0703f2eb632670/templates/spec-template.md#L34) | 先掃描歧義，最多五題、逐題推薦，接受後回填規格。以情境、動作、預期結果描述驗收 | 依代價排序，逐題確認。保留未解項，不硬套題數或自動改檔 |
| Superpowers [探索](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/brainstorming/SKILL.md#L52) [派工](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/subagent-driven-development/SKILL.md#L8) [回報](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/subagent-driven-development/references/handling-reports.md#L7) | 提問前先找答案。實作模式每項任務切新上下文並審查。缺上下文與工作受阻有不同處理 | 設計討論持續保留決策。獨立查核缺資料就回報，不編造 QA 通過或自動展開實作 |
| GSD [討論](https://github.com/gsd-build/get-shit-done/blob/bdcaab2c752d9a33a1a1ca9acf3a3c81fb991815/get-shit-done/workflows/discuss-phase.md#L37) [調度](https://github.com/gsd-build/get-shit-done/blob/bdcaab2c752d9a33a1a1ca9acf3a3c81fb991815/get-shit-done/workflows/plan-phase.md#L1301) [檢查](https://github.com/gsd-build/get-shit-done/blob/bdcaab2c752d9a33a1a1ca9acf3a3c81fb991815/agents/gsd-plan-checker.md#L39) [狀態](https://github.com/gsd-build/get-shit-done/blob/bdcaab2c752d9a33a1a1ca9acf3a3c81fb991815/get-shit-done/bin/lib/state.cjs#L41) | CONTEXT.md 保存討論，STATE.md 由程式讀寫。planner/checker 修訂迴圈追蹤輪次，到上限後交回使用者 | 沿用版號與未解問題。新證據才重查受影響部分，不自動循環重跑 |

### Agent 與外部系統

| 專案及原始檔 | Prompt、資料或調度機制 | 對本專案的取捨 |
|---|---|---|
| Agency Agents [UX](https://github.com/msitarzewski/agency-agents/blob/fd23acfd643df79c208da537d94a2ba7afc1fe6a/design/design-ux-architect.md#L19) [UI](https://github.com/msitarzewski/agency-agents/blob/fd23acfd643df79c208da537d94a2ba7afc1fe6a/design/design-ui-designer.md#L54) [調度](https://github.com/msitarzewski/agency-agents/blob/fd23acfd643df79c208da537d94a2ba7afc1fe6a/specialized/agents-orchestrator.md#L44) | UX 側重版面與 CSS 結構，UI 側重設計系統。Orchestrator 描述開發、QA、重試與升級 | 提取不同檢查面向。同一組畫面不必維持兩個人格，文字中的重試規則本身也不提供派工能力 |
| VoltAgent [API](https://github.com/VoltAgent/awesome-claude-code-subagents/blob/bb1ae62123a2025aa66124393cca74157f5e15ac/categories/01-core-development/api-designer.md#L12) [Organizer](https://github.com/VoltAgent/awesome-claude-code-subagents/blob/bb1ae62123a2025aa66124393cca74157f5e15ac/categories/09-meta-orchestration/agent-organizer.md#L60) | API Designer 先找當地慣例，允許寫入和 shell。Organizer 讀角色工具、排依賴，說明實際交接限制 | 採用由 caller 找慣例，移除產碼、寫入和預設存在的 context manager。API 本身是一條可單獨使用的分析流程 |
| wshobson [UI](https://github.com/wshobson/agents/blob/6bd882757248cbe78282d8625b61fec169bf3045/plugins/ui-design/agents/ui-designer.md#L16) [後端](https://github.com/wshobson/agents/blob/6bd882757248cbe78282d8625b61fec169bf3045/plugins/backend-development/agents/backend-architect.md#L21) [全端流程](https://github.com/wshobson/agents/blob/6bd882757248cbe78282d8625b61fec169bf3045/plugins/full-stack-orchestration/commands/full-stack-feature.md#L42) | 角色繼承模型。全端命令維護 state.json 的步驟、階段、產物與檢查點，後段要求多個 Task 呼叫 | 保留契約與已確認範圍，捨棄自動建目錄和跨平台未驗證的 Task 語法 |
| Awesome Copilot [GEM調度](https://github.com/github/awesome-copilot/blob/ea868734db309b254d2aad21a2e6bc04b71f2304/agents/gem-orchestrator.agent.md#L70) [研究](https://github.com/github/awesome-copilot/blob/ea868734db309b254d2aad21a2e6bc04b71f2304/agents/gem-researcher.agent.md#L30) [API](https://github.com/github/awesome-copilot/blob/ea868734db309b254d2aad21a2e6bc04b71f2304/agents/api-architect.agent.md#L12) [Planner](https://github.com/github/awesome-copilot/blob/ea868734db309b254d2aad21a2e6bc04b71f2304/agents/planner.agent.md#L7) | GEM 依相依性分波，保留會話 handle，研究員輸出狀態、來源與阻塞 JSON。API Architect 先向人要參數，Planner 組織計畫 | 查得到的參數先查。只交換該版查核所需內容，不能將會話 handle 當跨平台長期識別碼 |
| Multica [CLI](https://github.com/multica-ai/multica-cli/blob/58102d54d54437cc0ee240a06a331c1a7f44343a/skills/multica-cli/SKILL.md#L70) | profile、workspace、issue 與 comment thread 分層，讀取摘要和回覆有不同命令 | 只保留 externalRef、題號和版本。未來轉接程式另核對工作區、回覆身分與重複事件，不把留言自動視為核准 |

## 調度及失敗行為

1. 使用者提交目標、允許來源與範圍。主持人先查已知資料。Figma 的畫面和需求確立後，若有遠端操作，讀 API Skill。單獨查 API 可以略過 Figma。
2. 逐項對照觀察、專案用法、後端契約。不可把 UI、假資料、同一份型別的兩個引用當成兩個獨立來源。矛盾或缺少關鍵證據就留在 needs_input。
3. 由主持人按風險提問。提出的解法與已經選定的行為分開記錄。使用者要獨立查核，或跨版本、權限與資料異動存在重大風險時，建議將固定版號的交接 JSON 與去識別化證據交給第二個會話。
4. 主持人核對回報的設計 ID 及版號。問題成立就回到討論，實質變更增加版號並取消舊核准。沒有取得新回報時只可描述自查結果。驗證員不能授予 approved。
5. [VS Code 的子代理](https://code.visualstudio.com/docs/agents/run/subagents)有獨立上下文，[CLI 的委派](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/invoke-custom-agents)也受會話與工具限制。本版用兩端都能直接選取的角色，沒有強制使用特定平台的子代理 API。主角色繼承主機工具，請按[權限文件](https://docs.github.com/en/copilot/reference/custom-agents-configuration)縮限，驗證角色只開 read/search。

## 以訂單清單檢查角色分界

| 情境 | 預期行為 |
|---|---|
| Figma 有客戶排序，文件只列金額排序 | 先查同模組 client 和後端白名單，再討論限制欄位或擴充 API。不能只排目前頁面 |
| MCP 拒絕存取，只找到兩個前端檔案 | API 保留 unresolved。即使 schema 允許兩個不同 ID，驗證員仍應指出缺乏後端證據 |
| 使用者只回答「選 A，但保留排序」 | 更新該題和驗收條件，未核准整體。跨平台接續用相同 designId 和新的 revision |
| 驗證回報屬於 rev 2，現有 rev 3 | 不套用舊結論。若仍需要查核，重新提供受影響的證據 |
| 只改卡片留白 | 沿用設計系統，跳過 API 分析與獨立查核 |

以上為驗收情境。實際入口、用法及資料格式見[使用指南](FRONTEND_DESIGN.zh-TW.md)。
