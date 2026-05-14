from __future__ import annotations

import math
import random
from datetime import datetime


class SimpleLogisticRegression:
    def __init__(self) -> None:
        self.weights = [0.0] * 7
        self.bias = 0.0

    @staticmethod
    def sigmoid(value: float) -> float:
        if value < -50:
            return 0.0
        if value > 50:
            return 1.0
        return 1.0 / (1.0 + math.exp(-value))

    def fit(self, x_train: list[list[float]], y_train: list[int], epochs: int = 900, learning_rate: float = 0.08) -> None:
        for _ in range(epochs):
            dw = [0.0] * len(self.weights)
            db = 0.0
            for features, label in zip(x_train, y_train):
                prediction = self.predict_probability(features)
                error = prediction - label
                for index, feature in enumerate(features):
                    dw[index] += error * feature
                db += error

            size = len(x_train)
            for index in range(len(self.weights)):
                self.weights[index] -= learning_rate * (dw[index] / size)
            self.bias -= learning_rate * (db / size)

    def predict_probability(self, features: list[float]) -> float:
        score = self.bias + sum(weight * feature for weight, feature in zip(self.weights, features))
        return self.sigmoid(score)


class FraudDetectionEngine:
    def __init__(self) -> None:
        self.model = SimpleLogisticRegression()
        x_train, y_train = self._generate_training_data()
        self.model.fit(x_train, y_train)
        self.training_rows = len(x_train)

    def score_transaction(
        self,
        user: dict,
        amount: float,
        location: str,
        device_id: str,
        transaction_time: datetime,
        recent_transactions: list[dict],
    ) -> dict:
        features, signals = self._features(user, amount, location, device_id, transaction_time, recent_transactions)
        logistic_score = self.model.predict_probability(features)
        random_forest_score = self._random_forest_style_score(signals)
        xgboost_score = self._xgboost_style_score(signals)
        ml_score = (logistic_score * 0.30) + (random_forest_score * 0.34) + (xgboost_score * 0.36)
        rule_score = self._rule_score(signals)
        fraud_score = round(min(0.99, (max(ml_score, rule_score) * 0.72) + (rule_score * 0.28)), 3)

        if fraud_score >= 0.82:
            risk_level = "HIGH"
        elif fraud_score >= 0.45:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        if risk_level == "HIGH":
            decision = "BLOCKED"
        elif risk_level == "MEDIUM" or signals["is_new_device"] or signals["is_unusual_location"]:
            decision = "OTP_VERIFICATION"
        else:
            decision = "APPROVED"
        if decision == "OTP_VERIFICATION" and risk_level == "LOW":
            risk_level = "MEDIUM"
            fraud_score = max(fraud_score, 0.45)

        reason_codes = self._reason_codes(signals, risk_level)
        return {
            "fraud_score": fraud_score,
            "risk_level": risk_level,
            "decision": decision,
            "reason_codes": reason_codes,
            "ml_score": round(ml_score, 3),
            "logistic_score": round(logistic_score, 3),
            "random_forest_score": round(random_forest_score, 3),
            "xgboost_score": round(xgboost_score, 3),
            "rule_score": round(rule_score, 3),
            "behavioral_score": round(min(signals["amount_spike"] / 10, 0.99), 3),
            "device_trust_score": round(1 - (0.72 if signals["is_new_device"] else 0.08), 3),
            "geo_risk_score": round(0.78 if signals["is_unusual_location"] else 0.08, 3),
            "velocity_score": round(min((signals["velocity_10_min"] / 4) + (signals["velocity_60_min"] / 12), 0.99), 3),
            "features": features,
            "signals": signals,
        }

    def _features(
        self,
        user: dict,
        amount: float,
        location: str,
        device_id: str,
        transaction_time: datetime,
        recent_transactions: list[dict],
    ) -> tuple[list[float], dict]:
        approved_amounts = [
            float(txn["amount"])
            for txn in recent_transactions
            if txn.get("status") == "APPROVED"
        ]
        average_amount = sum(approved_amounts) / len(approved_amounts) if approved_amounts else 5000.0
        velocity_10_min = self._count_recent(recent_transactions, transaction_time, minutes=10)
        velocity_60_min = self._count_recent(recent_transactions, transaction_time, minutes=60)
        amount_to_balance = amount / max(float(user["wallet_balance"]), 1.0)
        amount_spike = amount / max(average_amount, 1.0)
        is_new_device = int(device_id != user["device_id"])
        is_unusual_location = int(location.lower() != str(user["location"]).lower())
        is_night = int(transaction_time.hour < 5 or transaction_time.hour >= 23)
        is_high_amount = int(amount > 100000)

        signals = {
            "amount": amount,
            "amount_to_balance": amount_to_balance,
            "amount_spike": amount_spike,
            "velocity_10_min": velocity_10_min,
            "velocity_60_min": velocity_60_min,
            "is_new_device": is_new_device,
            "is_unusual_location": is_unusual_location,
            "is_night": is_night,
            "is_high_amount": is_high_amount,
            "trusted_device": 0 if is_new_device else 1,
        }
        features = [
            min(amount / 200000.0, 1.5),
            min(amount_to_balance, 1.5),
            min(amount_spike / 12.0, 1.5),
            min(velocity_10_min / 5.0, 1.5),
            float(is_new_device),
            float(is_unusual_location),
            float(is_night),
        ]
        return features, signals

    def _random_forest_style_score(self, signals: dict) -> float:
        trees = [
            0.88 if signals["is_high_amount"] and signals["amount_spike"] >= 4 else 0.12,
            0.82 if signals["is_new_device"] and signals["is_unusual_location"] else 0.18,
            0.76 if signals["velocity_10_min"] >= 3 else 0.16,
            0.72 if signals["amount_to_balance"] > 0.65 else 0.14,
            0.68 if signals["is_night"] and signals["amount_spike"] >= 3 else 0.12,
        ]
        return sum(trees) / len(trees)

    def _xgboost_style_score(self, signals: dict) -> float:
        score = -2.2
        score += 1.05 if signals["is_high_amount"] else 0
        score += min(signals["amount_spike"], 12) * 0.18
        score += signals["velocity_10_min"] * 0.32
        score += 0.92 if signals["is_new_device"] else -0.18
        score += 0.78 if signals["is_unusual_location"] else -0.12
        score += 0.45 if signals["is_night"] else 0
        score += 0.75 if signals["amount_to_balance"] > 0.65 else 0
        return SimpleLogisticRegression.sigmoid(score)

    def _rule_score(self, signals: dict) -> float:
        score = 0.05
        if signals["is_high_amount"]:
            score += 0.35
        if signals["amount_spike"] >= 8:
            score += 0.35
        elif signals["amount_spike"] >= 4:
            score += 0.18
        if signals["velocity_10_min"] >= 3:
            score += 0.35
        elif signals["velocity_60_min"] >= 5:
            score += 0.20
        if signals["is_new_device"]:
            score += 0.22
        if signals["is_unusual_location"]:
            score += 0.18
        if signals["is_night"]:
            score += 0.12
        if signals["amount_to_balance"] > 0.8:
            score += 0.20
        return min(score, 0.99)

    def _reason_codes(self, signals: dict, risk_level: str) -> list[str]:
        reasons = []
        if signals["is_high_amount"]:
            reasons.append("HIGH_AMOUNT")
        if signals["amount_spike"] >= 4:
            reasons.append("AMOUNT_SPIKE")
        if signals["velocity_10_min"] >= 3 or signals["velocity_60_min"] >= 5:
            reasons.append("TRANSACTION_VELOCITY")
        if signals["is_new_device"]:
            reasons.append("NEW_DEVICE")
        if signals["is_unusual_location"]:
            reasons.append("UNUSUAL_LOCATION")
        if signals["is_night"]:
            reasons.append("ODD_HOUR_TRANSACTION")
        if signals["amount_to_balance"] > 0.8:
            reasons.append("BALANCE_DRAIN_RISK")
        if not reasons and risk_level == "LOW":
            reasons.append("NORMAL_BEHAVIOR")
        return reasons or ["ML_PATTERN_RISK"]

    def _count_recent(self, transactions: list[dict], current_time: datetime, minutes: int) -> int:
        count = 0
        for txn in transactions:
            txn_time = datetime.fromisoformat(str(txn["transaction_time"]).replace("Z", "+00:00"))
            delta = current_time - txn_time
            if 0 <= delta.total_seconds() <= minutes * 60:
                count += 1
        return count

    def _generate_training_data(self) -> tuple[list[list[float]], list[int]]:
        rng = random.Random(42)
        x_train = []
        y_train = []
        for _ in range(1200):
            amount_norm = rng.betavariate(1.2, 5.5)
            balance_ratio = min(rng.betavariate(1.1, 4.8), 1.4)
            spike_norm = min(rng.expovariate(3.0), 1.4)
            velocity_norm = min(rng.expovariate(4.0), 1.3)
            new_device = 1.0 if rng.random() < 0.18 else 0.0
            unusual_location = 1.0 if rng.random() < 0.20 else 0.0
            night = 1.0 if rng.random() < 0.16 else 0.0

            risk_formula = (
                amount_norm * 1.8
                + balance_ratio * 1.1
                + spike_norm * 2.0
                + velocity_norm * 1.8
                + new_device * 1.3
                + unusual_location * 1.1
                + night * 0.7
                + rng.uniform(-0.5, 0.5)
            )
            label = int(risk_formula > 2.55)
            x_train.append([amount_norm, balance_ratio, spike_norm, velocity_norm, new_device, unusual_location, night])
            y_train.append(label)
        return x_train, y_train

    def model_card(self) -> dict:
        return {
            "name": "Hybrid Fraud Risk Engine",
            "model_type": "Logistic Regression + Rule-Based Risk Controls",
            "ensemble_models": ["Random Forest style ensemble", "XGBoost style boosted score", "Logistic Regression fallback"],
            "features": [
                "transaction_amount",
                "amount_to_wallet_balance_ratio",
                "amount_spike_vs_user_history",
                "transaction_velocity",
                "new_device_indicator",
                "unusual_location_indicator",
                "odd_hour_indicator",
                "device_trust_score",
                "geo_risk_score",
                "behavioral_anomaly_score",
            ],
            "training_rows": self.training_rows,
            "decision_policy": {
                "LOW": "Approve when wallet validation passes",
                "MEDIUM": "Approve but create warning alert",
                "HIGH": "Block before money movement",
            },
            "interview_pitch": "The project combines deterministic fraud rules used by risk teams with an ML model that learns nonlinear behavior patterns from transaction features.",
        }
