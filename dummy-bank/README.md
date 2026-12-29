# Quantum Bank Dummy

Interface bancaria ficticia para pruebas QA. No procesa dinero ni usa servicios bancarios reales.

## Stack

- Python 3.12 con HTTP server estándar y SQLite
- HTML y CSS responsive
- TypeScript compilado a JavaScript
- unittest para API backend
- Playwright para E2E desktop y móvil

## Inicio

```powershell
cd dummy-bank
npm install
npm run build
npm run serve
```

Abre `http://127.0.0.1:8787`.

Credenciales dummy:

- Usuario: `qa.user`
- Contraseña: `Demo123!`

## Pruebas

```powershell
npm test
npx playwright install chromium
npm run test:e2e
npm audit
```

## Jenkins

The root Jenkinsfile runs the Python API tests, TypeScript build and Playwright desktop/mobile suite after the .NET and REST quality stages.

## Latest validation

- Python API: 6 tests passed
- Playwright: 10 tests passed across desktop and mobile
- Automated accessibility: 0 violations on the login screen
- npm audit: 0 vulnerabilities

- Python functional, negative and security: 15 tests passed
- Playwright desktop/mobile: 20 tests passed

## Functional negative, accessibility and security set

The Jenkins `Dummy bank` stage executes:

- Functional positive and negative API cases
- Invalid credentials and SQL-injection-shaped input
- Missing and expired authentication
- Invalid amounts, precision, recipients and text
- Idempotency conflict and logout revocation
- Security headers and protected-resource checks
- Malformed JSON and oversized payloads
- Desktop/mobile Playwright flows
- Axe accessibility checks on login and protected modules
- Card block/activate operations

## Bancolab modules

- Inicio with balance and activity summary
- Cuentas with current and savings balances
- Tarjetas with block/unblock actions
- Movimientos with transfer history
- Transferencias with idempotent transfers
- Pagos y recargas with balance updates
- Beneficiarios with creation
- Programados with scheduled-payment creation
- Metas de ahorro with goal creation
- Seguridad with demo security settings
- Préstamos with an interactive amortized-payment calculator

## Cobertura QA

- Login válido e inválido
- Sesión obligatoria
- Consulta de cuentas
- Transferencia válida
- Fondos insuficientes
- Monto inválido y límite
- Idempotencia repetida
- Conflicto de idempotencia
- Desktop y móvil
- Estados de carga, éxito y error

## Datos

La base `dummy-bank.db` se crea automáticamente y se excluye de Git. Ejecuta el servidor desde una copia limpia para reiniciar saldos e historial.
