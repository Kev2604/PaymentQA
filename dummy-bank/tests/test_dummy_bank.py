import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8787"


class DummyBankApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "dummy-bank.db").unlink(missing_ok=True)
        cls.server = subprocess.Popen(
            [sys.executable, str(ROOT / "server.py")],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=1) as response:
                    if response.status == 200:
                        return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("Dummy Bank server did not become ready")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=5)

    def request(self, method, path, payload=None, token=None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            f"{BASE_URL}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def login(self):
        status, body = self.request(
            "POST",
            "/api/login",
            {"username": "qa.user", "password": "Demo123!"},
        )
        self.assertEqual(status, 200)
        return body["token"]

    def raw_request(self, method, path, raw, token=None):
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            f"{BASE_URL}{path}",
            data=raw.encode("utf-8"),
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_health(self):
        status, body = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ready")

    def test_login_and_accounts(self):
        token = self.login()
        status, body = self.request("GET", "/api/accounts", token=token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(body["accounts"]), 2)

    def test_valid_transfer_and_idempotency(self):
        token = self.login()
        payload = {
            "recipient": "QA-1002",
            "amount": 25.50,
            "note": "QA regression",
            "idempotency_key": "qa-valid-transfer",
        }
        first_status, first = self.request("POST", "/api/transfers", payload, token)
        second_status, second = self.request("POST", "/api/transfers", payload, token)
        self.assertIn(first_status, (201, 200))
        self.assertIn(second_status, (200, 201))
        self.assertEqual(first["id"] if "id" in first else None, second["id"] if "id" in second else None)

    def test_insufficient_funds(self):
        token = self.login()
        status, body = self.request(
            "POST",
            "/api/transfers",
            {
                "recipient": "QA-1002",
                "amount": 999999,
                "note": "over limit",
                "idempotency_key": "qa-over-limit",
            },
            token,
        )
        self.assertEqual(status, 422)
        self.assertIn(body["code"], ("AMOUNT_LIMIT", "INSUFFICIENT_FUNDS"))

    def test_requires_authentication(self):
        status, body = self.request("GET", "/api/accounts")
        self.assertEqual(status, 401)
        self.assertEqual(body["code"], "UNAUTHORIZED")

    def test_idempotency_conflict(self):
        token = self.login()
        base = {
            "recipient": "QA-1002",
            "amount": 10,
            "note": "first",
            "idempotency_key": "qa-conflict",
        }
        self.request("POST", "/api/transfers", base, token)
        base["amount"] = 11
        status, body = self.request("POST", "/api/transfers", base, token)
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "IDEMPOTENCY_CONFLICT")

    def test_dashboard_cards_and_security_modules(self):
        token = self.login()
        status, dashboard = self.request("GET", "/api/dashboard", token=token)
        self.assertEqual(status, 200)
        self.assertIsNotNone(dashboard["account"])

        status, cards = self.request("GET", "/api/cards", token=token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(cards["cards"]), 2)

        status, security = self.request("GET", "/api/security", token=token)
        self.assertEqual(status, 200)
        self.assertTrue(security["two_factor"])

    def test_card_toggle(self):
        token = self.login()
        status, body = self.request("POST", "/api/cards/CARD-1001/toggle", {}, token)
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "Bloqueada")

        status, body = self.request("POST", "/api/cards/CARD-1001/toggle", {}, token)
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "Activa")

    def test_beneficiary_goal_and_scheduled_creation(self):
        token = self.login()

        status, beneficiary = self.request(
            "POST",
            "/api/beneficiaries",
            {"name": "QA Beneficiary", "account_number": "QA-2001"},
            token,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", beneficiary)

        status, goal = self.request(
            "POST",
            "/api/savings-goals",
            {"name": "Laptop QA", "target": 1200},
            token,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", goal)

        status, scheduled = self.request(
            "POST",
            "/api/scheduled",
            {"name": "QA recurring", "amount": 30, "execute_on": "2027-01-15"},
            token,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", scheduled)

    def test_dummy_payment_and_history(self):
        token = self.login()
        status, payment = self.request(
            "POST",
            "/api/pagos",
            {"service_name": "Recarga QA", "amount": 15},
            token,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", payment)

        status, history = self.request("GET", "/api/pagos", token=token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(history["payments"]), 1)

    def test_negative_login_and_sql_injection_attempt(self):
        for username in ("qa.user", "' OR 1=1 --"):
            status, body = self.request(
                "POST",
                "/api/login",
                {"username": username, "password": "wrong"},
            )
            self.assertEqual(status, 401)
            self.assertEqual(body["code"], "INVALID_CREDENTIALS")

    def test_negative_transfer_payloads(self):
        token = self.login()
        cases = [
            {"recipient": "QA-1002", "amount": 0, "idempotency_key": "negative-zero"},
            {"recipient": "QA-1002", "amount": 0.001, "idempotency_key": "negative-precision"},
            {"recipient": "UNKNOWN", "amount": 10, "idempotency_key": "negative-recipient"},
            {"recipient": "QA-1002", "amount": 10, "note": "\u0001", "idempotency_key": "negative-text"},
        ]
        for payload in cases:
            status, body = self.request("POST", "/api/transfers", payload, token)
            self.assertIn(status, (400, 422, 404))
            self.assertIn("code", body)

    def test_logout_revokes_token(self):
        token = self.login()
        status, body = self.request("POST", "/api/logout", {}, token)
        self.assertEqual(status, 200)
        status, body = self.request("GET", "/api/accounts", token=token)
        self.assertEqual(status, 401)
        self.assertEqual(body["code"], "UNAUTHORIZED")

    def test_security_headers(self):
        with urllib.request.urlopen(f"{BASE_URL}/", timeout=3) as response:
            headers = response.headers
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(headers["Referrer-Policy"], "no-referrer")
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_malformed_json_and_oversized_payload(self):
        status, body = self.raw_request("POST", "/api/login", "{bad json")
        self.assertEqual(status, 400)
        self.assertIn("code", body)

        token = self.login()
        status, body = self.raw_request("POST", "/api/transfers", " " * 5000, token)
        self.assertIn(status, (400, 413))


if __name__ == "__main__":
    unittest.main()
