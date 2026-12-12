# VS Code Chat Personal Skills

這個目錄是 Agent Skills catalog 的 canonical source，經 `scripts/build_plugin.py` 打包進 `plugin/skills/`。

每個可移植 skill 都採用 flat layout：

```text
skills/<skill-name>/SKILL.md
```

## 如何使用

在 Repository 根目錄執行 `python scripts/build_plugin.py` 產生 Agent Plugin（`plugin/`），再用 VS Code 的 **Install Plugin from Source** 載入；不再安裝到全域 `~/.copilot/skills/`。不要假設 Repository 根目錄的 `skills/` 會被 VS Code 自動載入。

工作流相關 Skill 與 [custom agents](../../../agents/) 搭配，目標為 **VS Code Local＋BYOK**：Skill 保存程序和資源，Custom Agent 保存工具限制、handoff 與 worker allowlist。Staged／branch review 另需 Frontend Review Dispatcher Extension，由程式批次派工、重試與保存結果；main agent 每個階段只接收索引位置，再分批讀取結果。其他 coordinator 保留 `agent/runSubagent` 編排。原生 Copilot 的 `task` 與設定格式需另外適配；見[相容性核對](../../../shared/skills/staged-review-workflow/references/vscode-copilot-compatibility.md)。

## 索引與驗證

- `SKILLS_MANIFEST.md`：已下載 skills 的來源、commit、原始路徑與用途。
- `VALIDATION_REPORT.md`：目錄、格式、參考連結、回歸測試及版本驗證的實際結果與限制。

## 2026-11-13 目錄狀態

目前共 56 個 Skills。`antd` 已併入 [ant-design](./ant-design/SKILL.md)，`writing-skills` 已併入 [skill-creator](./skill-creator/SKILL.md)，`tailwind-design-system` 已改為 [design-system-patterns](./design-system-patterns/SKILL.md) 的按需 references。

TDD、RHF、i18n 與設計指南已採其他主要來源並保留原名稱。專用無障礙與動畫效能套件不納入目錄；來源、移植限制與驗證請看 [更新報告](../docs/SKILL_REPLACEMENT_RESEARCH.zh-TW.md)。
