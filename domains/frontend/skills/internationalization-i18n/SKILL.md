---
name: internationalization-i18n
description: Localize with i18next, react-i18next, or i18next-cli 1.43.x through 1.67.x, including extraction, validation, namespaces, plurals, formatting, and RTL; preserve other i18n libraries.
license: MIT; see LICENSE and LICENSE.i18next
metadata:
  primary-source: https://github.com/i18next/i18next-cli
  primary-source-commit: 740a925c2a2b93e37c427bfd1a798708e68b7431
  primary-source-path: skills/i18next-localization
  target-cli-range: ">=1.43.0 <1.68.0"
  retained-source: https://github.com/secondsky/claude-skills
  retained-source-commit: 88378361314f558fb719aec0af9fd898ab36f0b2
  adaptation: Project-pinned CLI, local files by default and no implicit commits or service setup
---

# Internationalization

Inspect the framework, installed runtime/CLI versions, locales, namespaces, fallback chain, message format and extraction commands. Preserve the current i18n library; migration is a separate decision.

## Select the work

- **Add i18next or wrap hardcoded text:** [localization workflow](references/localization-workflow.md).
- **Runtime, plurals, namespaces, Intl or RTL:** [runtime patterns](references/runtime-patterns.md).
- **ICU/MF2 configured or explicitly requested:** [message formats](references/message-formats.md).
- **React-Intl or gettext:** [framework patterns](references/frameworks.md); preserve that library.
- **Translate established catalogs:** follow project terminology, interpolation syntax, previous translations and validation scripts. Setup is unnecessary.

## Version-matched CLI

Target i18next-cli 1.43.x through 1.67.x. Check runtime packages separately. Prefer project scripts and the lockfile-resolved binary. Inspect its --help and each subcommand's help before selecting flags. If a command is missing, use the existing workflow or edit scoped files manually. Avoid fetching a newer CLI to fill gaps.

## Reviewable changes

- Default to repository locale files. Use an explicitly chosen existing translation service; do not request credentials or upload text implicitly.
- Preview instrumentation with a dry run. Preserve existing edits and restrict transformations to selected files; use an isolated copy/worktree if a whole-project rewrite would mix changes. Read-only work needs no clean-tree gate.
- Install/configure the runtime and framework binding before inserting t calls.
- Preserve keys, namespaces, interpolation, rich text and server/client boundaries.
- Keep configured message syntax; native plurals do not require conversion to ICU.
- Extract and run configured lint/status, type/build and relevant unit/DOM checks. Status is not a translation-quality assessment.
- Do not auto-commit, overwrite agent settings or add service/MCP connections.

Report changed files/locales, validation, unresolved keys and translation-quality gaps.
