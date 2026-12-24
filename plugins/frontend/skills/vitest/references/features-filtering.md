# Filtering

Pass a path substring to narrow files and -t for a regular expression against the full test name, including suite names.

```sh
vitest run src/cart.test.ts -t "adds item"
vitest run src/cart.test.ts:15
vitest run --changed HEAD
vitest related --run src/cart.ts
vitest list --project unit
```

Line selection requires a complete filename with extension and the test declaration line. Use test.only locally and remove it before committing.
