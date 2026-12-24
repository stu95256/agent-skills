# Reporters

Use vitest run --reporter=verbose to see individual test results. Preserve console output when writing CI artifacts.

```ts
import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    reporters: ['default', 'junit'],
    outputFile: { junit: './reports/junit.xml' },
  },
})
```

Give concurrent jobs distinct paths. For sharded runs, collect blob reports and use vitest --merge-reports with the collected directory.
