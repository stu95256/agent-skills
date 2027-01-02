# Quick · one read-only inspection

Use only for an explicit Quick request or confirmed Quick selection. No delegation, remote comparison, ledger, validators or formal approval. No Dispatcher required.

1. Apply [baseline](../../code-review-and-quality/SKILL.md) and [finding gate](finding-gate.md) to every captured change. For a concrete domain risk consult the matching [routing row](skill-routing.md) and only its relevant criteria yourself. Never follow implementation steps.
2. Trace a real caller through the changed behavior. Compare the same input before and after, including a relevant boundary, failure or interleaving. Try to falsify each candidate using guards and supported versions. Finish the diff even after a finding. Collapse identical causes.
3. Run the [snapshot recheck](capture.md). Report in concise Traditional Chinese (Taiwan, zh-TW), labeled **Quick · 單人審查，未獨立驗證**. Include pinned identities, branch freshness if applicable, then issues by impact with path/line, trigger, expected vs actual, checked protection and correction. If clean say 「未發現可確認的問題」. If scope, evidence or recheck fails, report `Incomplete`, affected paths and why, retaining supported findings. Never issue `Approve` or imply verified tests. Flag high-risk changes for independent review without starting it automatically.
