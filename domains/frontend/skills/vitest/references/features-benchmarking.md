# Benchmarking

Use a *.bench.ts file and the project's Vitest 3.2 binary with vitest bench --run.

```ts
import { bench, describe } from 'vitest'

describe('lookup', () => {
  const items = Array.from({ length: 1000 }, (_, index) => index)
  const ids = new Set(items)
  bench('array', () => { items.includes(999) })
  bench('set', () => { ids.has(999) })
})
```

Keep setup outside timed callbacks and compare repeated runs under the same load.
