from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import time

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB_PATH = ROOT / "dummy-bank.db"
sessions: dict[str, tuple[str, float]] = {}
sessions_lock = threading.Lock()
SESSION_SECONDS = 30 * 60


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def password_hash(password: str, salt: str | None = None) -> str:
    resolved_salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        resolved_salt.encode("utf-8"),
        120_000,
    ).hex()
    return f"{resolved_salt}${derived}"


def password_matches(password: str, encoded: str) -> bool:
    try:
        salt, expected = encoded.split("$", 1)
    except ValueError:
        return False
    return secrets.compare_digest(password_hash(password, salt).split("$", 1)[1], expected)


def seed_database() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                account_type TEXT NOT NULL,
                balance_cents INTEGER NOT NULL,
                currency TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL,
                source_account_id TEXT NOT NULL,
                destination_account_id TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                note TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(source_account_id) REFERENCES accounts(id),
                FOREIGN KEY(destination_account_id) REFERENCES accounts(id),
                UNIQUE(source_account_id, idempotency_key)
            );
            CREATE TABLE IF NOT EXISTS cards (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                masked_number TEXT NOT NULL,
                card_type TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS beneficiaries (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                account_number TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS savings_goals (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                target_cents INTEGER NOT NULL,
                saved_cents INTEGER NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS scheduled_payments (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                execute_on TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                service_name TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            """
        )
        user = db.execute("SELECT id FROM users WHERE username = ?", ("qa.user",)).fetchone()
        if user is None:
            user_id = "user-qa"
            demo_password_hash = password_hash("Demo123!")
            db.execute(
                "INSERT INTO users(id, username, password_hash, name) VALUES (?, ?, ?, ?)",
                (user_id, "qa.user", demo_password_hash, "Alex QA"),
            )
            db.execute(
                "INSERT INTO users(id, username, password_hash, name) VALUES (?, ?, ?, ?)",
                ("user-qa2", "qa.second", demo_password_hash, "Sam QA"),
            )
            db.execute(
                "INSERT INTO accounts(id, user_id, name, account_type, balance_cents, currency) VALUES (?, ?, ?, ?, ?, ?)",
                ("QA-1001", user_id, "Cuenta corriente", "checking", 125000, "USD"),
            )
            db.execute(
                "INSERT INTO accounts(id, user_id, name, account_type, balance_cents, currency) VALUES (?, ?, ?, ?, ?, ?)",
                ("QA-1002", user_id, "Ahorros", "savings", 75000, "USD"),
            )
            db.execute(
                "INSERT INTO accounts(id, user_id, name, account_type, balance_cents, currency) VALUES (?, ?, ?, ?, ?, ?)",
                ("QA-2001", "user-qa2", "Cuenta destinataria", "checking", 25000, "USD"),
            )
            db.execute(
                "INSERT INTO cards(id,user_id,name,masked_number,card_type,status) VALUES (?, ?, ?, ?, ?, ?)",
                ("CARD-1001", user_id, "Visa Infinite Dummy", "**** **** **** 4242", "Crédito", "Activa"),
            )
            db.execute(
                "INSERT INTO cards(id,user_id,name,masked_number,card_type,status) VALUES (?, ?, ?, ?, ?, ?)",
                ("CARD-1002", user_id, "Débito Dummy", "**** **** **** 1001", "Débito", "Activa"),
            )
            db.execute(
                "INSERT INTO beneficiaries(id,user_id,name,account_number,bank_name) VALUES (?, ?, ?, ?, ?)",
                ("BEN-1001", user_id, "Sam QA", "QA-2001", "Bancolab Dummy"),
            )
            db.execute(
                "INSERT INTO savings_goals(id,user_id,name,target_cents,saved_cents) VALUES (?, ?, ?, ?, ?)",
                ("GOAL-1001", user_id, "Fondo de emergencia", 500000, 180000),
            )
            db.execute(
                "INSERT INTO scheduled_payments(id,user_id,name,amount_cents,execute_on,status) VALUES (?, ?, ?, ?, ?, ?)",
                ("SCH-1001", user_id, "Recarga de servicio ficticio", 4500, "2026-12-31", "Programado"),
            )
        else:
            legacy_users = db.execute(
                "SELECT id, password_hash FROM users WHERE username IN ('qa.user', 'qa.second')"
            ).fetchall()
            for legacy_user in legacy_users:
                if "$" not in legacy_user["password_hash"]:
                    db.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (password_hash("Demo123!"), legacy_user["id"]),
                    )


def cents(value: object) -> int:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("INVALID_AMOUNT")
    if amount <= 0:
        raise ValueError("INVALID_AMOUNT")
    if amount > Decimal("100000"):
        raise ValueError("AMOUNT_LIMIT")
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized != amount:
        raise ValueError("INVALID_PRECISION")
    return int(quantized * 100)


def safe_text(value: object, limit: int = 80) -> str:
    text = str(value).strip()[:limit]
    if any(ord(char) < 32 and char not in "\t" for char in text):
        raise ValueError("INVALID_TEXT")
    return text


class DummyBankHandler(BaseHTTPRequestHandler):
    server_version = "PaymentQADummyBank/1.0"

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")

    def send_json(self, status: HTTPStatus, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 4096:
            raise ValueError("PAYLOAD_TOO_LARGE")
        body = self.rfile.read(length)
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("INVALID_REQUEST")
        return parsed

    def bearer_user_id(self) -> str | None:
        authorization = self.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            return None
        token = authorization[7:].strip()
        with sessions_lock:
            session = sessions.get(token)
            if session is None:
                return None
            user_id, expires_at = session
            if expires_at <= time.time():
                sessions.pop(token, None)
                return None
            return user_id

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            self.send_json(HTTPStatus.OK, {"status": "ready"})
            return
        if path in {"/", "/index.html"}:
            self.send_file(WEB / "index.html", "text/html; charset=utf-8")
            return
        if path == "/styles.css":
            self.send_file(WEB / "styles.css", "text/css; charset=utf-8")
            return
        if path == "/app.js":
            self.send_file(WEB / "app.js", "text/javascript; charset=utf-8")
            return

        user_id = self.bearer_user_id()
        if user_id is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"code": "UNAUTHORIZED", "message": "Inicia sesión para continuar."})
            return

        if path == "/api/accounts":
            with connect() as db:
                rows = db.execute(
                    "SELECT id, name, account_type, balance_cents, currency FROM accounts WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {
                "accounts": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "type": row["account_type"],
                        "balance": row["balance_cents"] / 100,
                        "currency": row["currency"],
                    }
                    for row in rows
                ]
            })
            return

        if path == "/api/transactions":
            with connect() as db:
                rows = db.execute(
                    """
                    SELECT t.id, t.source_account_id, t.destination_account_id, t.amount_cents,
                           t.note, t.status, t.created_at,
                           da.name AS destination_name
                    FROM transactions t
                    JOIN accounts sa ON sa.id = t.source_account_id
                    JOIN accounts da ON da.id = t.destination_account_id
                    WHERE sa.user_id = ?
                    ORDER BY t.created_at DESC
                    LIMIT 100
                    """,
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {
                "transactions": [
                    {
                        "id": row["id"],
                        "direction": "debit",
                        "amount": row["amount_cents"] / 100,
                        "note": row["note"],
                        "counterparty": row["destination_name"],
                        "status": row["status"],
                        "created_at": row["created_at"],
                    }
                    for row in rows
                ]
            })
            return

        if path == "/api/dashboard":
            with connect() as db:
                account = db.execute(
                    "SELECT id, name, balance_cents, currency FROM accounts WHERE user_id = ? AND account_type = 'checking'",
                    (user_id,),
                ).fetchone()
                transaction_count = db.execute(
                    "SELECT COUNT(*) AS count FROM transactions t JOIN accounts a ON a.id = t.source_account_id WHERE a.user_id = ?",
                    (user_id,),
                ).fetchone()["count"]
            self.send_json(HTTPStatus.OK, {
                "account": None if account is None else {
                    "id": account["id"],
                    "name": account["name"],
                    "balance": account["balance_cents"] / 100,
                    "currency": account["currency"],
                },
                "transaction_count": transaction_count,
            })
            return

        if path == "/api/cards":
            with connect() as db:
                rows = db.execute(
                    "SELECT id,name,masked_number,card_type,status FROM cards WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {"cards": [dict(row) for row in rows]})
            return

        if path == "/api/beneficiaries":
            with connect() as db:
                rows = db.execute(
                    "SELECT id,name,account_number,bank_name FROM beneficiaries WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {"beneficiaries": [dict(row) for row in rows]})
            return

        if path == "/api/savings-goals":
            with connect() as db:
                rows = db.execute(
                    "SELECT id,name,target_cents,saved_cents FROM savings_goals WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {
                "goals": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "target": row["target_cents"] / 100,
                        "saved": row["saved_cents"] / 100,
                    }
                    for row in rows
                ]
            })
            return

        if path == "/api/scheduled":
            with connect() as db:
                rows = db.execute(
                    "SELECT id,name,amount_cents,execute_on,status FROM scheduled_payments WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {
                "scheduled": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "amount": row["amount_cents"] / 100,
                        "execute_on": row["execute_on"],
                        "status": row["status"],
                    }
                    for row in rows
                ]
            })
            return

        if path == "/api/pagos":
            with connect() as db:
                rows = db.execute(
                    "SELECT id,service_name,amount_cents,status,created_at FROM payments WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
                    (user_id,),
                ).fetchall()
            self.send_json(HTTPStatus.OK, {
                "payments": [
                    {
                        "id": row["id"],
                        "service_name": row["service_name"],
                        "amount": row["amount_cents"] / 100,
                        "status": row["status"],
                        "created_at": row["created_at"],
                    }
                    for row in rows
                ]
            })
            return

        if path == "/api/security":
            self.send_json(HTTPStatus.OK, {
                "two_factor": True,
                "session_timeout_minutes": 30,
                "trusted_devices": 1,
                "last_login": "Entorno de prueba local"
            })
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"code": "NOT_FOUND", "message": "Ruta no encontrada."})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self.read_json()
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
            code = str(error) if isinstance(error, ValueError) else "INVALID_REQUEST"
            self.send_json(HTTPStatus.BAD_REQUEST, {"code": code, "message": "Solicitud JSON inválida."})
            return

        if path == "/api/login":
            username = str(payload.get("username", "")).strip()
            password = str(payload.get("password", ""))
            with connect() as db:
                user = db.execute(
                    "SELECT id, name, password_hash FROM users WHERE username = ?",
                    (username,),
                ).fetchone()
            if user is None or not password_matches(password, user["password_hash"]):
                self.send_json(HTTPStatus.UNAUTHORIZED, {"code": "INVALID_CREDENTIALS", "message": "Usuario o contraseña inválidos."})
                return
            token = secrets.token_urlsafe(32)
            with sessions_lock:
                sessions[token] = (user["id"], time.time() + SESSION_SECONDS)
            self.send_json(HTTPStatus.OK, {"token": token, "name": user["name"]})
            return

        user_id = self.bearer_user_id()
        if user_id is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"code": "UNAUTHORIZED", "message": "Inicia sesión para continuar."})
            return

        if path == "/api/logout":
            authorization = self.headers.get("Authorization", "")
            token = authorization[7:].strip()
            with sessions_lock:
                sessions.pop(token, None)
            self.send_json(HTTPStatus.OK, {"status": "logged_out"})
            return

        if path == "/api/beneficiaries":
            try:
                name = safe_text(payload.get("name", ""), 80)
                account_number = safe_text(payload.get("account_number", ""), 30)
                bank_name = safe_text(payload.get("bank_name", "Bancolab Dummy"), 80)
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_TEXT", "message": "Texto no válido."})
                return
            if not name or not account_number:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_REQUEST", "message": "Nombre y cuenta son requeridos."})
                return
            beneficiary_id = f"BEN-{uuid.uuid4().hex[:8].upper()}"
            with connect() as db:
                db.execute(
                    "INSERT INTO beneficiaries(id,user_id,name,account_number,bank_name) VALUES (?, ?, ?, ?, ?)",
                    (beneficiary_id, user_id, name, account_number, bank_name),
                )
            self.send_json(HTTPStatus.CREATED, {"id": beneficiary_id, "message": "Beneficiario creado."})
            return

        if path == "/api/savings-goals":
            try:
                name = safe_text(payload.get("name", ""), 80)
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_TEXT", "message": "Texto no válido."})
                return
            try:
                target_cents = cents(payload.get("target"))
            except ValueError as error:
                self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": str(error), "message": "Meta no válida."})
                return
            if not name:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_REQUEST", "message": "El nombre de la meta es requerido."})
                return
            goal_id = f"GOAL-{uuid.uuid4().hex[:8].upper()}"
            with connect() as db:
                db.execute(
                    "INSERT INTO savings_goals(id,user_id,name,target_cents,saved_cents) VALUES (?, ?, ?, ?, 0)",
                    (goal_id, user_id, name, target_cents),
                )
            self.send_json(HTTPStatus.CREATED, {"id": goal_id, "message": "Meta creada."})
            return

        if path == "/api/scheduled":
            try:
                name = safe_text(payload.get("name", ""), 80)
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_TEXT", "message": "Texto no válido."})
                return
            execute_on = str(payload.get("execute_on", "")).strip()[:10]
            try:
                amount_cents = cents(payload.get("amount"))
            except ValueError as error:
                self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": str(error), "message": "Pago no válido."})
                return
            if not name or not execute_on:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_REQUEST", "message": "Nombre y fecha son requeridos."})
                return
            scheduled_id = f"SCH-{uuid.uuid4().hex[:8].upper()}"
            with connect() as db:
                db.execute(
                    "INSERT INTO scheduled_payments(id,user_id,name,amount_cents,execute_on,status) VALUES (?, ?, ?, ?, ?, 'Programado')",
                    (scheduled_id, user_id, name, amount_cents, execute_on),
                )
            self.send_json(HTTPStatus.CREATED, {"id": scheduled_id, "message": "Pago programado."})
            return

        if path == "/api/pagos":
            try:
                service_name = safe_text(payload.get("service_name", ""), 80)
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_TEXT", "message": "Texto no válido."})
                return
            try:
                amount_cents = cents(payload.get("amount"))
            except ValueError as error:
                self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": str(error), "message": "Pago no válido."})
                return
            if not service_name:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_REQUEST", "message": "El servicio es requerido."})
                return
            payment_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
            with connect() as db:
                source = db.execute(
                    "SELECT id,balance_cents FROM accounts WHERE user_id = ? AND account_type = 'checking'",
                    (user_id,),
                ).fetchone()
                if source is None or source["balance_cents"] < amount_cents:
                    self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": "INSUFFICIENT_FUNDS", "message": "Fondos insuficientes."})
                    return
                db.execute("UPDATE accounts SET balance_cents = balance_cents - ? WHERE id = ?", (amount_cents, source["id"]))
                db.execute(
                    "INSERT INTO payments(id,user_id,service_name,amount_cents,status,created_at) VALUES (?, ?, ?, ?, 'Completado', datetime('now'))",
                    (payment_id, user_id, service_name, amount_cents),
                )
            self.send_json(HTTPStatus.CREATED, {"id": payment_id, "message": "Pago completado."})
            return

        if path.startswith("/api/cards/") and path.endswith("/toggle"):
            card_id = path.split("/")[3]
            with connect() as db:
                card = db.execute("SELECT id,status FROM cards WHERE id = ? AND user_id = ?", (card_id, user_id)).fetchone()
                if card is None:
                    self.send_json(HTTPStatus.NOT_FOUND, {"code": "NOT_FOUND", "message": "Tarjeta no encontrada."})
                    return
                status = "Bloqueada" if card["status"] == "Activa" else "Activa"
                db.execute("UPDATE cards SET status = ? WHERE id = ?", (status, card_id))
            self.send_json(HTTPStatus.OK, {"status": status, "message": f"Tarjeta {status.lower()}."})
            return

        if path == "/api/transfers":
            recipient_id = str(payload.get("recipient", "")).strip()
            idempotency_key = str(payload.get("idempotency_key", "")).strip()
            try:
                note = safe_text(payload.get("note", ""))
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_TEXT", "message": "La nota contiene caracteres no válidos."})
                return
            if not recipient_id or len(idempotency_key) > 128:
                self.send_json(HTTPStatus.BAD_REQUEST, {"code": "INVALID_REQUEST", "message": "Datos de transferencia incompletos."})
                return
            if not idempotency_key:
                idempotency_key = str(uuid.uuid4())
            try:
                amount_cents = cents(payload.get("amount"))
            except ValueError as error:
                code = str(error)
                message = "El monto no es válido."
                self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": code, "message": message})
                return

            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                source = db.execute(
                    "SELECT id, balance_cents FROM accounts WHERE user_id = ? AND account_type = 'checking'",
                    (user_id,),
                ).fetchone()
                destination = db.execute("SELECT id FROM accounts WHERE id = ?", (recipient_id,)).fetchone()
                if source is None or destination is None:
                    db.rollback()
                    self.send_json(HTTPStatus.NOT_FOUND, {"code": "ACCOUNT_NOT_FOUND", "message": "Cuenta no encontrada."})
                    return

                existing = db.execute(
                    "SELECT id, amount_cents, destination_account_id, note, status, created_at FROM transactions WHERE source_account_id = ? AND idempotency_key = ?",
                    (source["id"], idempotency_key),
                ).fetchone()
                if existing is not None:
                    if (existing["amount_cents"] != amount_cents or existing["destination_account_id"] != recipient_id or existing["note"] != note):
                        db.rollback()
                        self.send_json(HTTPStatus.CONFLICT, {"code": "IDEMPOTENCY_CONFLICT", "message": "La clave ya fue usada con datos diferentes."})
                        return
                    db.rollback()
                    self.send_json(HTTPStatus.OK, {"message": "Transferencia ya procesada.", "idempotent": True, "id": existing["id"]})
                    return

                if source["balance_cents"] < amount_cents:
                    db.rollback()
                    self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"code": "INSUFFICIENT_FUNDS", "message": "Fondos insuficientes."})
                    return

                transaction_id = str(uuid.uuid4())
                created_at = "2026-01-01T00:00:00Z"
                db.execute(
                    "UPDATE accounts SET balance_cents = balance_cents - ? WHERE id = ?",
                    (amount_cents, source["id"]),
                )
                db.execute(
                    "UPDATE accounts SET balance_cents = balance_cents + ? WHERE id = ?",
                    (amount_cents, destination["id"]),
                )
                db.execute(
                    """
                    INSERT INTO transactions
                    (id, idempotency_key, source_account_id, destination_account_id, amount_cents, note, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'completed', datetime('now'))
                    """,
                    (transaction_id, idempotency_key, source["id"], destination["id"], amount_cents, note),
                )
                db.commit()
            self.send_json(HTTPStatus.CREATED, {"message": "Transferencia completada.", "id": transaction_id, "idempotent": False})
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"code": "NOT_FOUND", "message": "Ruta no encontrada."})

    def send_file(self, path: Path, content_type: str) -> None:
        if not path.is_file():
            self.send_json(HTTPStatus.NOT_FOUND, {"code": "NOT_FOUND", "message": "Archivo no encontrado."})
            return
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    seed_database()
    server = ThreadingHTTPServer(("127.0.0.1", 8787), DummyBankHandler)
    print("Dummy Bank running at http://127.0.0.1:8787")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
