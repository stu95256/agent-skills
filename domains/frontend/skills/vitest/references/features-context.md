# Test context

Use the local expect and onTestFinished from the test context for concurrent tests. Define fixtures with test.extend and release resources after await use(value).

```ts
import { test as base } from 'vitest'

const test = base.extend<{ cart: string[] }>({
  cart: async ({}, use) => {
    const items: string[] = []
    await use(items)
    items.length = 0
  },
})

test('starts empty', ({ cart, expect }) => {
  expect(cart).toHaveLength(0)
})
```
