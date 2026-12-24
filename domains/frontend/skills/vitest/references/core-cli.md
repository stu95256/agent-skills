# Vitest 3.2 CLI

Use the project script or installed binary from the package root. Forward options after -- with npm run.

```sh
vitest run src/cart.test.ts
vitest watch src/cart.test.ts
vitest run -t "calculates total"
vitest run --project unit --coverage
vitest list --filesOnly
vitest run --update src/cart.test.ts
```

Review snapshot changes before accepting updates. Use vitest --help --expand-help for the installed flags.
