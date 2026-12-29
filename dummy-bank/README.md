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
