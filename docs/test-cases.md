# REST contract cases

Run sequentially against a local instance. All amounts are synthetic.

| ID | Scenario | Method and route | Input | HTTP | Expected values |
|---|---|---|---|---|---|
| TC-01 | Health | GET /health | — | 200 | {"status": "ready"} |
| TC-02 | Create DOP payment | POST /payments | {"amount": 150.25, "currency": "DOP"} | 201 | {"amount": 150.25, "currency": "DOP"} |
| TC-03 | Read created payment | GET /payments/{{paymentId}} | — | 200 | {"amount": 150.25, "currency": "DOP"} |
| TC-04 | Negative amount | POST /payments | {"amount": -1, "currency": "DOP"} | 422 | {"code": "INVALID_AMOUNT"} |
| TC-05 | Zero amount | POST /payments | {"amount": 0, "currency": "USD"} | 422 | {"code": "INVALID_AMOUNT"} |
| TC-06 | Unsupported currency | POST /payments | {"amount": 10, "currency": "EUR"} | 422 | {"code": "INVALID_CURRENCY"} |
| TC-07 | Sub-cent amount | POST /payments | {"amount": 0.001, "currency": "USD"} | 422 | {"code": "INVALID_AMOUNT_PRECISION"} |
| TC-08 | Amount above limit | POST /payments | {"amount": 1000001, "currency": "DOP"} | 422 | {"code": "INVALID_AMOUNT"} |
| TC-09 | Lowercase currency | POST /payments | {"amount": 10, "currency": "usd"} | 422 | {"code": "INVALID_CURRENCY"} |
| TC-10 | Unknown payment | GET /payments/00000000-0000-0000-0000-000000000000 | — | 404 | {"code": "NOT_FOUND"} |
| TC-11 | One US cent | POST /payments | {"amount": 0.01, "currency": "USD"} | 201 | {"amount": 0.01, "currency": "USD"} |

Successful creation also requires a GUID and matching Location header. Rejected payments must not return an ID.
Payment creation requires `X-API-Key` and `Idempotency-Key`. Lookup also requires `X-API-Key`. Unit and integration tests additionally cover missing authentication, missing idempotency, repeated keys, conflicting keys, and SQLite persistence.