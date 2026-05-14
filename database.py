from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path


BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "fraud_detection.sqlite3"


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(reset: bool = False) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    if reset and DB_PATH.exists():
        DB_PATH.unlink()

    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
              user_id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              wallet_balance REAL NOT NULL,
              device_id TEXT NOT NULL,
              location TEXT NOT NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
              transaction_id TEXT PRIMARY KEY,
              sender_id TEXT NOT NULL,
              receiver_id TEXT NOT NULL,
              amount REAL NOT NULL,
              transaction_time TEXT NOT NULL,
              location TEXT NOT NULL,
              device_id TEXT NOT NULL,
              status TEXT NOT NULL,
              risk_level TEXT NOT NULL,
              fraud_score REAL NOT NULL,
              reason_codes TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY(sender_id) REFERENCES users(user_id),
              FOREIGN KEY(receiver_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS alerts (
              alert_id TEXT PRIMARY KEY,
              transaction_id TEXT NOT NULL,
              severity TEXT NOT NULL,
              message TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY(transaction_id) REFERENCES transactions(transaction_id)
            );

            CREATE TABLE IF NOT EXISTS otp_verifications (
              otp_id TEXT PRIMARY KEY,
              transaction_id TEXT NOT NULL,
              otp_code TEXT NOT NULL,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL,
              verified_at TEXT,
              FOREIGN KEY(transaction_id) REFERENCES transactions(transaction_id)
            );
            """
        )
        conn.commit()


def seed_if_empty() -> None:
    with get_connection() as conn:
        existing = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
        if existing:
            return

        now = datetime.now(timezone.utc)
        users = [
            ("USR-1001", "Aanchal Sharma", 185000.0, "IPHONE-15-AAN", "Jaipur"),
            ("USR-1002", "Ravi Mehta", 92000.0, "PIXEL-8-RAV", "Mumbai"),
            ("USR-1003", "Priya Nair", 64000.0, "SAMSUNG-S23-PRI", "Bengaluru"),
            ("USR-1004", "Karan Singh", 210000.0, "ONEPLUS-12-KAR", "Delhi"),
            ("USR-1005", "Neha Gupta", 78000.0, "IPHONE-14-NEH", "Pune"),
        ]
        conn.executemany(
            """
            INSERT INTO users (user_id, name, wallet_balance, device_id, location, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [(user_id, name, balance, device, location, now.isoformat()) for user_id, name, balance, device, location in users],
        )

        sample_transactions = [
            ("TXN-SEED-001", "USR-1001", "USR-1002", 2500, now - timedelta(days=5), "Jaipur", "IPHONE-15-AAN", "APPROVED", "LOW", 0.08, ["NORMAL_BEHAVIOR"]),
            ("TXN-SEED-002", "USR-1001", "USR-1003", 4800, now - timedelta(days=4), "Jaipur", "IPHONE-15-AAN", "APPROVED", "LOW", 0.11, ["NORMAL_BEHAVIOR"]),
            ("TXN-SEED-003", "USR-1002", "USR-1005", 7200, now - timedelta(days=3), "Mumbai", "PIXEL-8-RAV", "APPROVED", "LOW", 0.15, ["NORMAL_BEHAVIOR"]),
            ("TXN-SEED-004", "USR-1003", "USR-1004", 115000, now - timedelta(days=2, hours=4), "Kolkata", "UNKNOWN-DEVICE", "BLOCKED", "HIGH", 0.93, ["HIGH_AMOUNT", "NEW_DEVICE", "UNUSUAL_LOCATION"]),
            ("TXN-SEED-005", "USR-1001", "USR-1004", 3500, now - timedelta(hours=4), "Jaipur", "IPHONE-15-AAN", "APPROVED", "LOW", 0.09, ["NORMAL_BEHAVIOR"]),
            ("TXN-SEED-006", "USR-1004", "USR-1002", 158000, now - timedelta(hours=2), "Delhi", "ONEPLUS-12-KAR", "BLOCKED", "HIGH", 0.86, ["HIGH_AMOUNT", "AMOUNT_SPIKE"]),
            ("TXN-SEED-007", "USR-1002", "USR-1003", 28000, now - timedelta(minutes=22), "Pune", "NEW-DEVICE-RAV", "OTP_VERIFICATION", "MEDIUM", 0.58, ["NEW_DEVICE", "UNUSUAL_LOCATION"]),
        ]
        conn.executemany(
            """
            INSERT INTO transactions (
              transaction_id, sender_id, receiver_id, amount, transaction_time,
              location, device_id, status, risk_level, fraud_score, reason_codes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    txn_id,
                    sender,
                    receiver,
                    amount,
                    txn_time.isoformat(),
                    location,
                    device,
                    status,
                    risk,
                    score,
                    json.dumps(reasons),
                    now.isoformat(),
                )
                for txn_id, sender, receiver, amount, txn_time, location, device, status, risk, score, reasons in sample_transactions
            ],
        )

        conn.executemany(
            """
            INSERT INTO alerts (alert_id, transaction_id, severity, message, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("ALT-SEED-01", "TXN-SEED-004", "CRITICAL", "Blocked transaction with new device, new location, and high amount.", now.isoformat()),
                ("ALT-SEED-02", "TXN-SEED-006", "CRITICAL", "Blocked amount spike above normal user behavior.", now.isoformat()),
                ("ALT-SEED-03", "TXN-SEED-007", "WARNING", "OTP verification required for new device and unusual location.", now.isoformat()),
            ],
        )
        conn.execute(
            """
            INSERT INTO otp_verifications (otp_id, transaction_id, otp_code, status, created_at, verified_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("OTP-SEED-01", "TXN-SEED-007", "123456", "PENDING", now.isoformat(), None),
        )
        conn.commit()
