# Quality program

## Release gates

1. The project must build with .NET 10 with zero warnings and zero errors.
2. The API must pass all 11 contract cases.
3. JUnit and JSON reports must be created for every run.
4. `npm audit --omit=dev` must report zero vulnerabilities.
5. Security and accessibility findings must be reviewed before release.
6. The .NET test project must pass 17 or more tests.
7. No NuGet or npm package audit findings may exist.
8. The load probe must complete with zero failed health requests.

## Automated quality controls

- Loopback-only startup in `tests/ci.cjs`
- Built-in Node.js HTTP contract runner in `tests/run.cjs`
- Release build verification in Jenkins
- JUnit publication and report archival in Jenkins
- Concurrent, process-level payment isolation in the local simulator
- Unit and integration tests under `Tests/`
- SQLite idempotency persistence
- API-key and idempotency-key contract tests
- Correlation and security-header checks
- Lightweight concurrent load probe

## Coverage and residual risks

The suite covers health, creation, lookup, validation, precision, limits, currencies, unknown records, authentication, idempotency, persistence, and unknown records. Residual risks include real settlement, external identity systems, distributed concurrency, advanced rate limiting, visual UI accessibility, and sustained production-scale load.
