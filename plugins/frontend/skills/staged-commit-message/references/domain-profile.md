# Frontend commit-message profile

Stack-specific evidence mapping, type hints and examples for `staged-commit-message`. The generic contract in `SKILL.md` always wins; this file only supplies frontend vocabulary.

## Type hints

| Type | Frontend signals |
|---|---|
| `feat` | UI capability, route, interaction, API request capability, form/table feature |
| `fix` | API response handling, state bugs, route bugs, form bugs, rendering issues |
| `style` | CSS, Tailwind classes, design tokens or Ant Design styling without behavior change |
| `perf` | reduce re-renders, optimize grid rendering, memoize hot paths |
| `build` | Vite, bundling, package scripts, path aliases (`build: add Vite path alias resolution`) |
| `ci` | `ci: run frontend typecheck on pull requests` |
| `chore` | `chore: update frontend lint configuration` |

## Frontend context classification

Infer the context from paths, exports, route definitions, component names, API client names, tests, and changed symbols. Write that context inside the description.

| Evidence | Context phrase examples | Example output |
|---|---|---|
| route/page files, route config, `pages/`, `app/`, screen components | `on login page`, `to order list`, `on user profile page` | `fix: preserve login redirect target after sign-in` |
| React component or UI module | `in user table`, `to date range filter`, `in filter panel` | `feat: add clear button to date range filter` |
| visual-only CSS/Tailwind/token changes | `on dashboard cards`, `in report page`, `on settings form` | `style: refine responsive spacing on dashboard cards` |
| API client, service, request params, response mapping | `in user API requests`, `in order API client`, `in account service` | `fix: handle empty order detail responses in API client` |
| shared utility or helper | `in shared formatter`, `in date helper`, `in validators` | `fix: handle null values in shared date formatter` |
| React hook or state flow | `in user search hook`, `for order filters` | `fix: avoid stale filter state in user search hook` |
| Ant Design component usage | `on settings form`, `in edit modal`, `on user table` | `style: align Ant Design form spacing on settings page` |
| AG Grid config, row identity, cell renderers | `in user table`, `in order grid` | `fix: stabilize AG Grid row identity in user table` |
| React Hook Form, Zod, validation | `in profile form`, `after server validation` | `fix: preserve form errors after server validation` |
| i18n files or translation keys | `for user table`, `on order list` | `fix: add missing user table translation labels` |
| React Router navigation, params, loaders/actions | `when switching report tabs`, `to account detail page` | `fix: preserve search params when switching report tabs` |

Context priority:

1. User-facing page or route name.
2. Stable component or domain name.
3. API client, service, or request boundary.
4. Shared module such as formatter, validator, hook, or utility.
5. Package or app name in a monorepo.
6. `frontend` only when the change is truly cross-cutting.

Avoid raw file names unless they are the clearest stable module name.

## Additional examples

| Staged intent | Good output | Bad output |
|---|---|---|
| AG Grid row id bug | `fix: stabilize AG Grid row identity in user table` | `fix(ag-grid): fix rows` |
| Missing translations | `fix: add missing user table translation labels` | `fix(i18n): update translations` |
| Vite alias config | `build: add Vite path alias resolution` | `chore(vite): modify config` |
