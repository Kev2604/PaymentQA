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

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB_PATH = ROOT / "dummy-bank.db"
sessions: dict[str, str] = {}
sessions_lock = threading.Lock()


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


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
            """
        )
        user = db.execute("SELECT id FROM users WHERE username = ?", ("qa.user",)).fetchone()
        if user is None:
            user_id = "user-qa"
            password_hash = hashlib.sha256(b"Demo123!").hexdigest()
            db.execute(
                "INSERT INTO users(id, username, password_hash, name) VALUES (?, ?, ?, ?)",
                (user_id, "qa.user", password_hash, "Alex QA"),
            )
            db.execute(
                "INSERT INTO users(id, username, password_hash, name) VALUES (?, ?, ?, ?)",
                ("user-qa2", "qa.second", hashlib.sha256(b"Demo123!").hexdigest(), "Sam QA"),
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
            return sessions.get(token)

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
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            with connect() as db:
                user = db.execute(
                    "SELECT id, name FROM users WHERE username = ? AND password_hash = ?",
                    (username, password_hash),
                ).fetchone()
            if user is None:
                self.send_json(HTTPStatus.UNAUTHORIZED, {"code": "INVALID_CREDENTIALS", "message": "Usuario o contraseña inválidos."})
                return
            token = secrets.token_urlsafe(32)
            with sessions_lock:
                sessions[token] = user["id"]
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

        if path == "/api/transfers":
            recipient_id = str(payload.get("recipient", "")).strip()
            idempotency_key = str(payload.get("idempotency_key", "")).strip()
            note = str(payload.get("note", "")).strip()[:80]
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
