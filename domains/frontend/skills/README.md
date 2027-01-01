# 前端技能來源

這個目錄存放前端專用技能。共用技能與角色來自 [shared](../../../shared/) 與 [workflows](../../../workflows/)，前端選用準則位於 [overlays](../overlays/)，兩者在建置時整合進同一份套件。

在儲存庫根目錄執行下列命令。

```bash
python scripts/build.py --plugin frontend
python scripts/validate.py --plugin frontend
```

產物位於 `plugins/frontend/`，每個技能保留 `skills/<skill-name>/SKILL.md`。請修改來源後重新建置。不要將建置產物手動複製到個人技能目錄，以免同名角色或技能遮蔽。

從 VS Code Chat、Ubuntu 或 Multica 執行 Staged 與 Branch Review 時，請使用 **Frontend Review** 與完整套件中的 Python 派工流程。初審和驗證透過獨立 Copilot CLI 程序執行。實作同樣使用獨立 Copilot CLI，技能建立流程另沿用 VS Code Local。詳見[安裝指南](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md)、[角色分工](../docs/AGENTS.md)與[使用範例](../docs/AGENT_USAGE_GUIDE.zh-TW.md)。

## 索引與驗證

- [來源清單](../SKILLS_MANIFEST.md) 列出技能來源、commit、原始路徑與用途。
- [過往驗證報告](../VALIDATION_REPORT.md) 與[更新研究](../docs/SKILL_REPLACEMENT_RESEARCH.zh-TW.md) 記錄當時的版本和採用依據。當前數量以 [plugin.config.json](../plugin.config.json) 和本次建置驗證為準。
- `antd` 已併入 [ant-design](ant-design/SKILL.md)，`writing-skills` 已併入 [skill-creator](skill-creator/SKILL.md)，`tailwind-design-system` 改用 [design-system-patterns](design-system-patterns/SKILL.md) 的按需參考資料。
