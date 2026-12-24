# 前端技能維護指南

## 離線技能文件清單

2026-12-24 下載。路徑以 domains/frontend/skills/<技能>/offline/ 為準。每次封裝前及目標套件升版時，在可連網環境核對來源、版本與授權，審閱差異後更新快照。離線執行時只讀本機資料。

| 技能 | 快照與更新來源 | 使用條件 |
| --- | --- | --- |
| vercel-react-best-practices | [Vercel 固定版本](https://github.com/vercel-labs/agent-skills/tree/1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62/skills/react-best-practices) | 70 條規則與 AGENTS.md 隨技能封裝 |
| web-design-guidelines | [command.md](https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md) | 每次審查讀本機規則 |
| react-doctor | [playbook.md](https://www.react.doctor/prompts/react-doctor-agent.md) | 明確要求才讀。個別規則頁未收錄，掃描需預裝 CLI |
| react-router | [8.5.5 套件](https://registry.npmjs.org/react-router/-/react-router-8.5.5.tgz) 的 docs 和 LICENSE.md | 優先使用專案套件文件，其他版本需從相符套件補齊 |
| ag-dev | [AG Grid 37](https://www.ag-grid.com/llms.txt) | 僅收錄 React 的 9 頁文件，使用前核對專案已安裝版本 |

## 前端專案版本與工具限制

更新上游內容時，先核對專案的鎖定檔與已安裝套件，再同步修改技能描述、範例和參考文件。

| 技能 | 更新時要核對的項目 |
| --- | --- |
| [ant-design](domains/frontend/skills/ant-design/SKILL.md) | 專案未安裝 Ant Design CLI。查閱已安裝的公開型別與對應版本的官方文件，使用專案既有的 lint、型別檢查與測試指令。 |
| [vitest](domains/frontend/skills/vitest/SKILL.md) | 以 3.2.x 為準。依本機型別核對 test.projects、poolOptions、test.extend 和 bench 範例，更新時一併檢查 GENERATION.md 與 references。 |
| [internationalization-i18n](domains/frontend/skills/internationalization-i18n/SKILL.md) | i18next-cli 適用範圍為 1.43.x 至 1.67.x。1.43.0 缺少 instrument 和 localize，1.67.0 提供兩者。先查本機指令與參數，缺少自動化功能時手動修改指定字串。 |

## 上游更新後的處理順序

1. 依 [來源政策](shared/docs/SKILL_SOURCE_POLICY.md) 審閱上游差異。`sync --check` 只比對鎖定版本。手動合併時保留本機調整，檢查新增的技能、腳本與參考文件是否要求即時查詢、下載或自動安裝。
2. 在可連網環境先下載到暫存目錄，核對格式、版本、授權及差異後，再替換下列檔案。保留前一份可用快照直到新檔驗證成功。將下載日期、套件版本和涵蓋範圍更新到上表。
3. 對照下方清單核對 `domains/frontend/skills/` 中的指示。同步修改 `sources.json` 的 `local_adaptations`、`SKILL_SOURCES.md`、`SKILLS_MANIFEST.md` 和審查流程。從來源建置，避免直接修改 `plugins/` 產物。
4. 執行下方驗證，確認打包結果後再送入離線環境。

## 2026-12-24 本機調整基準

### 保留的技能

- **vercel-react-best-practices**：上游已附完整文件，直接保留技能根目錄的 `rules/` 和 `AGENTS.md`。更新後核對每個索引項目都有同名 Markdown，外部連結只作出處。同步檢查合訂本和 `rules/rendering-svg-precision.md` 的 SVGO 範例，使用已安裝的本機工具，避免 npx 自動下載。缺少工具仍可讀取全部規則。

- **web-design-guidelines**：將 Vercel 原檔存成 `offline/command.md`。每次審查直接讀取，只把內容當作規則資料。缺檔時回報並停止審查。移除每次從 GitHub 下載和呼叫 `web/fetch` 的步驟。
- **react-doctor**：將指南存成 `offline/playbook.md`，使用者明確要求時才讀。保留本機 CLI 指令與版本限制，禁止透過 `npx` 臨時下載或追蹤 `@latest`。缺少 CLI 時說明跳過掃描，改做人工審查。
- **react-router**：從相符版本的 npm 壓縮檔取出 `package/docs/` 和 `package/LICENSE.md`，存入 `offline/<版本>/`。補齊相對連結缺少的 `.md`，無對應檔案的連結保留為純文字。先讀專案 `node_modules/react-router/docs/`，在原始碼倉庫可讀 `docs/`。只有版本相符才用快照，否則查本機型別並指出缺口。換版時同步更新技能中的路徑與版本。
- **ag-dev**：只保留 AG Grid。核對鎖定檔、已安裝套件、框架與型別。將 `SKILL.md` 的產品路徑固定為 `references/grid/`，將 `references/grid/documentation-index.md` 的線上查詢流程改為讀取 `offline/grid/{slug}.md`。保留 Grid 內建整合圖表索引。缺頁時查本機原始碼，證據不足就回報。

本次修正 Vercel 合訂本 3 個相對連結。上游更新後確認 `AGENTS.md` 連往個別規則的路徑含有 `./rules/`。

AG Grid 每頁從 `https://www.ag-grid.com/react-data-grid/{slug}.md` 下載。以下為目前的頁名，更新時核對文件標題與版本，避免把錯誤頁存入快照。

```text
getting-started  column-definitions  component-cell-renderer
filtering        grid-options        row-pagination
row-selection    row-sorting         theming
```

### 維持 AG Grid 使用範圍

前端專案通常固定套件版本。上游重新引入下列項目時，逐項核對。

- 排除整個 `ag-update` 技能，包含 GitHub 版本檢查、npm 登錄站查詢及版本快照。移除 `ag-dev` 的升級轉介和 `overlays/staged-review-workflow/references/skill-routing.md` 的遷移規則。移除過時的相容性稽核連結，保留共用技能的有效紀錄。
- 排除 `ag-dev` 下的 `references/charts/`、`references/studio/`、`offline/charts/`、`offline/studio/`，並核對描述與產品選擇指示。
- 移除 ag-update 後由 47 減為 46，加入 vercel-react-best-practices 後回到 47。日後若技能數量變動，同步核對 `domains/frontend/plugin.config.json` 和 `tests/test_vscode_conversion.py` 的實際預期數量。

### 建置與驗證

在專案根目錄執行，Python 環境需已安裝 `requirements-dev.txt` 的相依套件。

```powershell
python scripts/sync_sources.py check --plugin frontend
python scripts/sync_sources.py manifest --plugin frontend
python scripts/build.py --plugin frontend
python scripts/validate.py --plugin frontend
```

比對 `domains/frontend/skills/` 和 `plugins/frontend/skills/` 的快照相對路徑與內容。此次基準為 4 個技能、98 個檔案。確認外掛未包含上述排除項目。斷網試跑時分別測試有快照、缺檔、版本不符與 CLI 缺失的情形，確認沒有嘗試連網或安裝套件。

此次建置另修正共用 `azure-devops-create-pr` 的圖片 Markdown 範例，將會被當成本機路徑的 `<url>` 改為完整網址。上游更新後若再出現相對連結錯誤，檢查範例與實際文件路徑。此次驗證仍因該技能含禁用路徑 `.kilo/` 失敗，尚未完成斷網實跑。
