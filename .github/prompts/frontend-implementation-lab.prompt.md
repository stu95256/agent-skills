---
description: Run the isolated frontend Copilot worker lab from this checkout
agent: agent
---

Use the terminal at the agent-skills repository root. Follow the [M4 instructions](../../workflows/implementation/docs/implementation-v2/CLI.zh-TW.md). Never edit the checkout or start a production implementation.

For a parallel orders exercise, run `uv run scripts/implementation.py orders-lab --offline` unless the user explicitly selected live Copilot workers. Offline mode needs no model inventory. Report simulation status, plan path, dependency batches, queue, projectChecks and the final SHA, then stop. For live orders, use the steps below with `orders-lab` in place of `copilot-lab`. Explain that four tasks and final review require 13 sessions on success, with additional calls for repairs. Use `--repairs 0` if the user wants no retries. Report projectChecks as well as role evidence. Never silently switch modes.

1. Run `uv run scripts/implementation.py runtime --models`. If provided, pass the user's trusted absolute standalone CLI path as a quoted `--cli` argument on both commands. On failure, report the blocker. Never display credentials.
2. Present only the returned BYOK IDs. For each role offer its selected model’s supported efforts and default. Ask for any missing role selections before starting three potentially billable sessions. Only accept literal IDs from the inventory. Never substitute an unavailable model.
3. Run `uv run scripts/implementation.py copilot-lab --model IMPLEMENTER --verifier-model VERIFIER --reviewer-model REVIEWER --effort IMPLEMENTER_LEVEL --verifier-effort VERIFIER_LEVEL --reviewer-effort REVIEWER_LEVEL` with each placeholder replaced by its selected ID or effort. Only use this built-in exercise. Never run commands from worker responses.
4. Report the status, root, role models and sessions, queue evidence and integrationHead. Preserve failed labs. Explain the limits of the exercise. Stop without pushing or creating PR material.
