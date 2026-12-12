# Project-Curated Content

Project-maintained cross-domain skills, agents, instructions, review core documents and tooling are stored under `shared/`.

Domain-specific upstream or adapted skills must be declared in that domain's `sources.json`. Shared adaptations record their provenance here and retain the upstream license alongside the skill.

The shared catalog includes staged/branch review workflows, staged commit, Azure DevOps PR, review and implementation agent templates, skill-authoring agents, shared instructions and review core contracts.

| Shared skill | Provenance | Local adaptation |
|---|---|---|
| [`code-review-and-quality`](skills/code-review-and-quality/SKILL.md) | [Addy Osmani's original skill](https://github.com/addyosmani/agent-skills/tree/aeac41d4d005999432bb7312f7ff06383a91d59d/skills/code-review-and-quality), [MIT](skills/code-review-and-quality/LICENSE) | Shared evidence-first baseline and stack-neutral references. Workflow dispatch and verdicts stay with the coordinator and automation. |
