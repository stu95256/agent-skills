# Projects

Vitest 3.2 supports test.projects. Preserve existing workspace files unless migration is requested. Use distinct names and select one with vitest run --project dom.

```ts
import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    projects: [
      { extends: true, test: { name: 'unit', include: ['src/**/*.unit.test.ts'], environment: 'node' } },
      { extends: true, test: { name: 'dom', include: ['src/**/*.dom.test.tsx'], environment: 'jsdom' } },
    ],
  },
})
```

Use extends: true for inline projects sharing root settings. Configure coverage and reporters at the root. Check file globs with vitest list before moving tests.
