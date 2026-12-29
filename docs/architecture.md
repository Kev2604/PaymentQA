# Architecture

## Runtime

ASP.NET Core Minimal API with layered components:

- `Domain/`: validation rules and API response contracts
- `Data/`: EF Core SQLite entities and repository abstraction
- `Program.cs`: composition, security headers, authentication, correlation, and endpoints
- `Tests/`: unit and integration tests
- `tests/run.cjs`: dependency-free external contract suite
- `tests/load.cjs`: lightweight concurrent health check

## Payment lifecycle

1. The caller supplies `X-API-Key` and `Idempotency-Key`.
2. The API validates amount, currency, precision, and limits.
3. The repository checks the idempotency key.
4. SQLite stores one synthetic payment per unique key.
5. Repeated identical requests return the original payment.
6. Reused keys with different data return HTTP 409.

## Operational boundaries

- Development and CI bind to loopback.
- Production requires `PAYMENT_API_KEY`.
- `PAYMENT_DB_PATH` selects the SQLite file.
- No real customer, settlement, account, or banking integration exists.
