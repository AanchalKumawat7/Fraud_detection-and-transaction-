from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from database import DB_PATH, get_connection, init_db, seed_if_empty
from fraud_model import FraudDetectionEngine


BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
ENGINE = FraudDetectionEngine()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def row_to_dict(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in row.keys()}


def parse_time(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict | list) -> None:
    body = json.dumps(payload, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler: BaseHTTPRequestHandler, status: int, body: bytes, content_type: str) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def get_users() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT user_id, name, wallet_balance, device_id, location FROM users ORDER BY name"
        ).fetchall()
        return [row_to_dict(row) for row in rows]


def get_transactions(limit: int = 50) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
              t.transaction_id,
              t.sender_id,
              sender.name AS sender_name,
              t.receiver_id,
              receiver.name AS receiver_name,
              t.amount,
              t.transaction_time,
              t.location,
              t.device_id,
              t.status,
              t.risk_level,
              t.fraud_score,
              t.reason_codes
            FROM transactions t
            JOIN users sender ON sender.user_id = t.sender_id
            JOIN users receiver ON receiver.user_id = t.receiver_id
            ORDER BY datetime(t.created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [row_to_dict(row) for row in rows]


def get_recent_sender_transactions(conn: sqlite3.Connection, sender_id: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT amount, transaction_time, location, device_id, status, fraud_score
        FROM transactions
        WHERE sender_id = ?
        ORDER BY datetime(transaction_time) DESC
        LIMIT 100
        """,
        (sender_id,),
    ).fetchall()
    return [row_to_dict(row) for row in rows]


def get_analytics() -> dict:
    with get_connection() as conn:
        total_users = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
        total_transactions = conn.execute("SELECT COUNT(*) AS count FROM transactions").fetchone()["count"]
        blocked = conn.execute(
            "SELECT COUNT(*) AS count FROM transactions WHERE status = 'BLOCKED'"
        ).fetchone()["count"]
        approved = conn.execute(
            "SELECT COUNT(*) AS count FROM transactions WHERE status = 'APPROVED'"
        ).fetchone()["count"]
        otp_required = conn.execute(
            "SELECT COUNT(*) AS count FROM transactions WHERE status = 'OTP_VERIFICATION'"
        ).fetchone()["count"]
        avg_score = conn.execute(
            "SELECT COALESCE(AVG(fraud_score), 0) AS score FROM transactions"
        ).fetchone()["score"]
        high_risk = conn.execute(
            "SELECT COUNT(*) AS count FROM transactions WHERE risk_level = 'HIGH'"
        ).fetchone()["count"]
        volume = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS amount FROM transactions WHERE status = 'APPROVED'"
        ).fetchone()["amount"]
        alerts = conn.execute(
            """
            SELECT alert_id, transaction_id, severity, message, created_at
            FROM alerts
            ORDER BY datetime(created_at) DESC
            LIMIT 8
            """
        ).fetchall()
        heatmap = conn.execute(
            """
            SELECT location, risk_level, COUNT(*) AS count, ROUND(AVG(fraud_score), 3) AS avg_score
            FROM transactions
            GROUP BY location, risk_level
            ORDER BY avg_score DESC, count DESC
            """
        ).fetchall()
        return {
            "total_users": total_users,
            "total_transactions": total_transactions,
            "approved": approved,
            "blocked": blocked,
            "otp_required": otp_required,
            "high_risk": high_risk,
            "average_fraud_score": round(float(avg_score), 3),
            "approved_volume": round(float(volume), 2),
            "alerts": [row_to_dict(row) for row in alerts],
            "heatmap": [row_to_dict(row) for row in heatmap],
        }


def get_pending_otps() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
              o.otp_id,
              o.transaction_id,
              o.otp_code,
              o.status AS otp_status,
              t.amount,
              t.fraud_score,
              t.risk_level,
              sender.name AS sender_name,
              receiver.name AS receiver_name
            FROM otp_verifications o
            JOIN transactions t ON t.transaction_id = o.transaction_id
            JOIN users sender ON sender.user_id = t.sender_id
            JOIN users receiver ON receiver.user_id = t.receiver_id
            WHERE o.status = 'PENDING'
            ORDER BY datetime(o.created_at) DESC
            """
        ).fetchall()
        return [row_to_dict(row) for row in rows]


def create_transaction(payload: dict) -> tuple[int, dict]:
    required = ["sender_id", "receiver_id", "amount", "location", "device_id"]
    missing = [field for field in required if field not in payload or payload[field] in ("", None)]
    if missing:
        return 400, {"error": f"Missing required fields: {', '.join(missing)}"}

    try:
        amount = float(payload["amount"])
    except (TypeError, ValueError):
        return 400, {"error": "Amount must be a number"}
    if amount <= 0:
        return 400, {"error": "Amount must be greater than zero"}

    sender_id = str(payload["sender_id"])
    receiver_id = str(payload["receiver_id"])
    if sender_id == receiver_id:
        return 400, {"error": "Sender and receiver must be different users"}

    transaction_time = parse_time(payload.get("transaction_time"))
    location = str(payload["location"])
    device_id = str(payload["device_id"])

    with get_connection() as conn:
        sender = conn.execute("SELECT * FROM users WHERE user_id = ?", (sender_id,)).fetchone()
        receiver = conn.execute("SELECT * FROM users WHERE user_id = ?", (receiver_id,)).fetchone()
        if not sender or not receiver:
            return 404, {"error": "Sender or receiver user was not found"}

        recent_transactions = get_recent_sender_transactions(conn, sender_id)
        prediction = ENGINE.score_transaction(
            user=row_to_dict(sender),
            amount=amount,
            location=location,
            device_id=device_id,
            transaction_time=transaction_time,
            recent_transactions=recent_transactions,
        )

        has_balance = float(sender["wallet_balance"]) >= amount
        status = prediction["decision"] if has_balance else "BLOCKED"
        if not has_balance:
            prediction["reason_codes"].append("INSUFFICIENT_BALANCE")
            prediction["risk_level"] = "HIGH"
            prediction["fraud_score"] = max(prediction["fraud_score"], 0.95)

        transaction_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
        conn.execute(
            """
            INSERT INTO transactions (
              transaction_id, sender_id, receiver_id, amount, transaction_time,
              location, device_id, status, risk_level, fraud_score, reason_codes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction_id,
                sender_id,
                receiver_id,
                amount,
                transaction_time.isoformat(),
                location,
                device_id,
                status,
                prediction["risk_level"],
                prediction["fraud_score"],
                json.dumps(prediction["reason_codes"]),
                now_iso(),
            ),
        )

        if status == "APPROVED":
            conn.execute(
                "UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?",
                (amount, sender_id),
            )
            conn.execute(
                "UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?",
                (amount, receiver_id),
            )

        if status == "OTP_VERIFICATION":
            otp_code = "123456"
            conn.execute(
                """
                INSERT INTO otp_verifications (otp_id, transaction_id, otp_code, status, created_at, verified_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (f"OTP-{uuid.uuid4().hex[:8].upper()}", transaction_id, otp_code, "PENDING", now_iso(), None),
            )

        if prediction["risk_level"] in {"MEDIUM", "HIGH"} or status in {"BLOCKED", "OTP_VERIFICATION"}:
            severity = "CRITICAL" if prediction["risk_level"] == "HIGH" else "WARNING"
            message = f"{severity}: {transaction_id} {status} at score {prediction['fraud_score']:.2f} because {', '.join(prediction['reason_codes'])}"
            conn.execute(
                """
                INSERT INTO alerts (alert_id, transaction_id, severity, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (f"ALT-{uuid.uuid4().hex[:8].upper()}", transaction_id, severity, message, now_iso()),
            )

        conn.commit()

    return 201, {
        "transaction_id": transaction_id,
        "status": status,
        "fraud_score": prediction["fraud_score"],
        "risk_level": prediction["risk_level"],
        "reason_codes": prediction["reason_codes"],
        "otp_code": "123456" if status == "OTP_VERIFICATION" else None,
        "model_scores": {
            "random_forest": prediction["random_forest_score"],
            "xgboost": prediction["xgboost_score"],
            "logistic": prediction["logistic_score"],
        },
        "message": {
            "APPROVED": "Transaction approved",
            "OTP_VERIFICATION": "OTP verification required",
            "BLOCKED": "Transaction blocked for risk control",
        }[status],
    }


def preview_transaction(payload: dict) -> tuple[int, dict]:
    required = ["sender_id", "amount", "location", "device_id"]
    missing = [field for field in required if field not in payload or payload[field] in ("", None)]
    if missing:
        return 400, {"error": f"Missing required fields: {', '.join(missing)}"}

    try:
        amount = float(payload["amount"])
    except (TypeError, ValueError):
        return 400, {"error": "Amount must be a number"}
    if amount <= 0:
        return 400, {"error": "Amount must be greater than zero"}

    sender_id = str(payload["sender_id"])
    transaction_time = parse_time(payload.get("transaction_time"))

    with get_connection() as conn:
        sender = conn.execute("SELECT * FROM users WHERE user_id = ?", (sender_id,)).fetchone()
        if not sender:
            return 404, {"error": "Sender user was not found"}

        recent_transactions = get_recent_sender_transactions(conn, sender_id)
        prediction = ENGINE.score_transaction(
            user=row_to_dict(sender),
            amount=amount,
            location=str(payload["location"]),
            device_id=str(payload["device_id"]),
            transaction_time=transaction_time,
            recent_transactions=recent_transactions,
        )

        decision = prediction["decision"]
        would_block = decision == "BLOCKED" or float(sender["wallet_balance"]) < amount
        if float(sender["wallet_balance"]) < amount and "INSUFFICIENT_BALANCE" not in prediction["reason_codes"]:
            prediction["reason_codes"].append("INSUFFICIENT_BALANCE")
            prediction["risk_level"] = "HIGH"
            prediction["fraud_score"] = max(prediction["fraud_score"], 0.95)
            would_block = True
            decision = "BLOCKED"

    return 200, {
        "fraud_score": prediction["fraud_score"],
        "risk_level": prediction["risk_level"],
        "reason_codes": prediction["reason_codes"],
        "decision": "BLOCKED" if would_block else decision,
        "model_scores": {
            "random_forest": prediction["random_forest_score"],
            "xgboost": prediction["xgboost_score"],
            "logistic": prediction["logistic_score"],
            "rules": prediction["rule_score"],
        },
        "signal_scores": {
            "behavioral": prediction["behavioral_score"],
            "device_trust": prediction["device_trust_score"],
            "geo_risk": prediction["geo_risk_score"],
            "velocity": prediction["velocity_score"],
        },
        "explanation": "Preview only. No database entry is created until you click the transfer button.",
    }


def verify_otp(payload: dict) -> tuple[int, dict]:
    transaction_id = str(payload.get("transaction_id", ""))
    otp_code = str(payload.get("otp_code", ""))
    if not transaction_id or not otp_code:
        return 400, {"error": "transaction_id and otp_code are required"}

    with get_connection() as conn:
        otp = conn.execute(
            "SELECT * FROM otp_verifications WHERE transaction_id = ? AND status = 'PENDING'",
            (transaction_id,),
        ).fetchone()
        if not otp:
            return 404, {"error": "No pending OTP found for this transaction"}
        if otp["otp_code"] != otp_code:
            return 400, {"error": "Invalid OTP code"}

        txn = conn.execute("SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)).fetchone()
        sender = conn.execute("SELECT * FROM users WHERE user_id = ?", (txn["sender_id"],)).fetchone()
        if float(sender["wallet_balance"]) < float(txn["amount"]):
            conn.execute("UPDATE transactions SET status = 'BLOCKED' WHERE transaction_id = ?", (transaction_id,))
            conn.execute("UPDATE otp_verifications SET status = 'FAILED', verified_at = ? WHERE otp_id = ?", (now_iso(), otp["otp_id"]))
            conn.commit()
            return 400, {"error": "Insufficient balance during OTP verification"}

        conn.execute("UPDATE transactions SET status = 'APPROVED' WHERE transaction_id = ?", (transaction_id,))
        conn.execute("UPDATE otp_verifications SET status = 'VERIFIED', verified_at = ? WHERE otp_id = ?", (now_iso(), otp["otp_id"]))
        conn.execute("UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?", (txn["amount"], txn["sender_id"]))
        conn.execute("UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?", (txn["amount"], txn["receiver_id"]))
        conn.commit()

    return 200, {"message": "OTP verified and transaction approved", "transaction_id": transaction_id, "status": "APPROVED"}


def reset_demo_data() -> dict:
    init_db(reset=True)
    seed_if_empty()
    return {"message": "Demo users, transactions, and alerts were reset"}


class AppHandler(BaseHTTPRequestHandler):
    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/styles.css", "/app.js"} or parsed.path.startswith("/static/"):
            self.send_response(200)
            self.end_headers()
            return
        if parsed.path.startswith("/api/"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/":
            return self.serve_static("index.html")
        if path == "/styles.css":
            return self.serve_static("styles.css")
        if path == "/app.js":
            return self.serve_static("app.js")
        if path.startswith("/static/"):
            return self.serve_static(path.replace("/static/", "", 1))
        if path == "/api/users":
            return json_response(self, 200, get_users())
        if path == "/api/transactions":
            limit = int(query.get("limit", ["50"])[0])
            return json_response(self, 200, get_transactions(limit=limit))
        if path == "/api/analytics":
            return json_response(self, 200, get_analytics())
        if path == "/api/model":
            return json_response(self, 200, ENGINE.model_card())
        if path == "/api/otp":
            return json_response(self, 200, get_pending_otps())

        return json_response(self, 404, {"error": "Route not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return json_response(self, 400, {"error": "Invalid JSON body"})

        if parsed.path == "/api/transactions":
            status, response = create_transaction(payload)
            return json_response(self, status, response)
        if parsed.path == "/api/risk-preview":
            status, response = preview_transaction(payload)
            return json_response(self, status, response)
        if parsed.path == "/api/reset":
            return json_response(self, 200, reset_demo_data())
        if parsed.path == "/api/otp/verify":
            status, response = verify_otp(payload)
            return json_response(self, status, response)

        return json_response(self, 404, {"error": "Route not found"})

    def serve_static(self, filename: str) -> None:
        path = (STATIC_DIR / filename).resolve()
        if not str(path).startswith(str(STATIC_DIR.resolve())) or not path.exists():
            return json_response(self, 404, {"error": "File not found"})
        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }
        text_response(self, 200, path.read_bytes(), content_types.get(path.suffix, "text/plain"))

    def log_message(self, format: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {format % args}")


def main() -> None:
    init_db()
    seed_if_empty()
    host = "127.0.0.1"
    port = 8000
    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Smart Digital Payment & Fraud Detection System running at http://{host}:{port}")
    print(f"SQLite database: {DB_PATH}")
    server.serve_forever()


if __name__ == "__main__":
    main()
