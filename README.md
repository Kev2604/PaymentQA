# Payment API | REST regression suite

A local payment simulator for exercising REST contracts, persistence, security controls and Jenkins CI. No real payments, external services or customer records are involved.

## Local execution

1. Open PaymentQA.csproj in Visual Studio with ASP.NET and web development and the .NET 10 SDK. Start the PaymentQA profile without debugging. Check http://127.0.0.1:5182/health.
2. Import tests/payments.postman_collection.json into Postman Desktop. Run the full collection in order. The lookup depends on the ID returned by the creation request.
3. With Node.js 22 or later and npm available, run the following from the project directory while the API is running.

```powershell
npm ci
npm test
npm run load
npm audit --omit=dev
```

Inspect reports/results.xml and reports/results.json. A nonzero exit code signals a failed run. The repository includes package-lock.json for reproducible installs.

## Quality standards

- Functional contract: `docs/test-cases.md`
- Quality gates: `QUALITY.md`
- Security review: `SECURITY-REVIEW.md`
- Accessibility: `ACCESSIBILITY.md`
- Evidence: `evidence/README.md`

The CI runner uses only built-in Node.js modules, so no package dependencies are required. It executes against loopback only, generates JUnit and JSON evidence, and exits nonzero on any failed case.

## Authentication

Set `PAYMENT_API_KEY` for the process. In Production startup fails when the key is missing. Payment creation and lookup require `X-API-Key`. Creation also requires `Idempotency-Key`.
Optional `PAYMENT_API_KEYS` accepts semicolon-separated additional API keys for separate local principals.

## Persistence

Set `PAYMENT_DB_PATH` to a SQLite file. The default is `payments.db` in the content root. The database is synthetic and can be replaced or deleted for local tests.

## Dummy banking UI

A complete visual banking simulator is available in [dummy-bank/](/C:/Users/KFsil/Downloads/PaymentQA/PaymentQA/dummy-bank/).

It uses Python and SQLite for the backend, and HTML/CSS/TypeScript for the responsive interface. Run `npm install`, `npm run build`, and `npm run serve` inside that folder. It includes unittest API coverage and Playwright desktop/mobile E2E tests.

## Architecture

Postman Desktop, the dependency-free Node.js runner or the .NET test project send requests to an ASP.NET Core Minimal API. EF Core SQLite persists synthetic payments by idempotency key. API-key authentication and correlation IDs are enforced for payment operations. There is no real settlement.

## CI and review

Use a Jenkins Pipeline from SCM with the root Jenkinsfile, JUnit plugin and an isolated Linux agent labeled linux with .NET 10 SDK, Node.js 22, npm and port 5182 available. The runner starts the Release build, polls health, executes the dependency-free contract runner and stops the API. Jenkins publishes JUnit and archives raw outputs. Jenkins does not perform Git push operations.

## Scope

See docs/test-cases.md and reports/template.md. The error contract does not prove absence of side effects. A useful next increment is a test-only ledger fixture to compare balances before and after rejected requests, followed by idempotency checks for retries.
