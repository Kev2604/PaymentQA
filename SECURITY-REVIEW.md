# Security review

Review date: 2026-12-29

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | C:\Users\KFsil\Downloads\PaymentQA\PaymentQA\Program.cs | 9-12, 28 | Invalid monetary precision and missing upper limit | 9/10 |
| 2 | 🟡 MEDIUM | C:\Users\KFsil\Downloads\PaymentQA\PaymentQA\Program.cs | 6 | Missing authentication and authorization boundary | 8/10 |
| 3 | 🟡 MEDIUM | C:\Users\KFsil\Downloads\PaymentQA\PaymentQA\Jenkinsfile | 10-17 | Vulnerable third-party runner dependency graph | 8/10 |
| 4 | 🟡 MEDIUM | C:\Users\KFsil\Downloads\PaymentQA\PaymentQA\tests\ci.cjs | 6 | External binding risk outside the loopback-only CI runner | 8/10 |

## Resolution

- `DOP` and `USD` amounts are limited to two decimal places and 1,000,000 units.
- Payment endpoints require `X-API-Key` and creation requires `Idempotency-Key`.
- SQLite persists synthetic payments and uniquely indexes idempotency keys.
- The CI runner and local test URL are restricted to `127.0.0.1`.
- Baseline response headers reject MIME sniffing, framing, referrer leakage, and default resource loading.
- Newman and its vulnerable dependency graph were replaced with a dependency-free Node.js runner.
- A simple API key remains appropriate only for the simulator. Production identity, tenant authorization, secret rotation, HTTPS termination, and real settlement require a production platform design.
- Idempotency conflict handling is shared across sequential and race paths.
- Payment records are scoped to a key-derived owner ID for create and lookup isolation.
- Payment responses disable caching, the health response avoids environment disclosure, and production adds HSTS/HTTPS controls.
- Fixed-window rate limiting is enabled for payment and lookup endpoints.
- Integration coverage includes conflicts, key boundaries, unauthenticated lookup, ownership isolation, and cache headers.
- Jenkins runs warnings-as-errors, NuGet/npm audits, contract tests, and the load probe.
