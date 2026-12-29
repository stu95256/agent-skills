# Backend Review 使用指南

後端套件提供 **Backend Review**、**Backend Reviewer**、**Backend Security Reviewer** 和 **Backend Review Validator**。共用技能包含基礎程式碼品質、Staged、Branch、提交訊息及 Azure DevOps PR 工作流程。17 項後端專業技能涵蓋 Spring、MongoDB、gRPC、訊息、契約、稽核、防重及整合測試等主題，詳細清單見[技能索引](../SKILLS_MANIFEST.md)。

## 啟動

依[安裝指南](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md) 在 Ubuntu 或 VS Code 終端機設定 CLI 登入與模型。下例請改成已校驗套件的絕對路徑和帳號可用的模型 ID。

```bash
export REVIEW_PLUGIN_DIR="/opt/agent-skills/plugins/backend"
export REVIEW_MODEL="claude-sonnet-5.5"
export REVIEW_VALIDATOR_MODEL="$REVIEW_MODEL"
dispatcher="$REVIEW_PLUGIN_DIR/skills/staged-review-workflow/scripts/review_dispatch.py"
python3 "$dispatcher" doctor --plugin-dir "$REVIEW_PLUGIN_DIR"
```

本機檢查通過後，可執行下列命令啟動真正的 Coordinator。開始模型請求會消耗額度。

```bash
copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent backend-review --model "$REVIEW_MODEL"
```

請在會話中提供實際的儲存庫絕對路徑，並明確指定審查範圍。

| 請求範例 | 審查範圍 |
|---|---|
| 請對 /srv/repos/service 執行 branch review，source feature/orders，target master。 | 固定 source、target 和 merge base，檢查 merge base 到 source 的提交，忽略未提交修正 |
| 請對 /srv/repos/service 執行輕量 staged review。 | 只讀指定 checkout 的 Git index，回報前核對 HEAD 與 index |
| 請對 /srv/repos/service 執行 Quick staged review。 | 單人直接檢查同一份快照並重驗，不派工 |

一般終端機的 Branch 預設 source 為目前分支，target 為 `master`。Multica 工作需明確提供 source 及儲存庫，避免把任務工作目錄當成開發者的 checkout。要檢查原本暫存區，請用同一台主機上的原 checkout 及 `in_place`。另一個 worktree 有自己的 index。

## 判定規則

- Deep 為預設，每個必要技能與範圍各派兩位獨立審查者，以不同角度檢查完整範圍。另獨立驗證全部覆蓋和所有候選問題。
- 明示 `light` 或「輕量」才使用輕量模式。每個必要技能與範圍至少一人，保留具體檢查紀錄。獨立驗證全部候選問題及高風險、拆分或重派的覆蓋範圍。
- 明示 Quick 才由目前 Agent 直接檢查。結果標為未經獨立驗證，不簽發正式核准。

依[後端選擇規則](../overlays/staged-review-workflow/references/skill-routing.md) 判定需額外檢查的風險。授權、租戶隔離或信任邊界變更須套用安全規則。Deep 與輕量模式透過 [Python 批次派工](../../../shared/skills/staged-review-workflow/references/batch-dispatch.md) 執行，缺少必要能力時回報 `Incomplete`。Azure 比對無法進行時註明略過。完整判定見[審查契約](../../../shared/skills/staged-review-workflow/references/review-contract.md)。
