---
name: vitest-configuration
description: Configure Vitest with vite.config.ts or vitest.config.ts
---

# Configuration

Vitest reads configuration from `vitest.config.ts` or `vite.config.ts`. It shares the same config format as Vite.

A separate vitest.config.ts takes priority. Merge existing Vite aliases and plugins when tests depend on them.

```ts
import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    environment: 'node',
    setupFiles: ['./test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    pool: 'forks',
    poolOptions: { forks: { singleFork: true } },
  },
})
```

Use singleFork only for suites requiring a shared process. For DOM tests install the matching environment and select jsdom or happy-dom. Use test.projects for multiple configurations. Keep coverage settings under test.coverage and match the provider package to the installed Vitest version.
