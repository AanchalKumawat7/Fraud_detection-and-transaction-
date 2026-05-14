# AI-Powered Financial Transaction & Fraud Detection System

An interview-ready fintech project inspired by digital payment and lending platforms such as KreditBee, Paytm, PhonePe, and banking apps.

The system simulates a real money-transfer workflow:

1. User sends a transaction request.
2. Wallet balance and sender/receiver details are validated.
3. A hybrid fraud engine checks rules and ML risk signals.
4. The transaction receives a fraud score and risk level.
5. Low/medium-risk transfers are approved, high-risk transfers are blocked.
6. Transactions, wallet balances, and alerts are stored in SQLite.
7. A dashboard shows analytics and transaction monitoring.

## Run The Project

```bash
python3 app.py
```

Open:

```text
http://127.0.0.1:8000
```

No external packages are required. The project uses only Python standard library modules.

## Interview Talking Points

- Built a real-time transaction monitoring system for a fintech use case.
- Implemented a digital wallet simulation with sender, receiver, balance updates, and transaction history.
- Designed a hybrid fraud detection system using both business rules and machine learning.
- Engineered risk features such as transaction velocity, amount spike, unusual location, unknown device, night-time behavior, and wallet-drain risk.
- Used SQLite to persist users, transactions, fraud scores, risk levels, and suspicious activity alerts.
- Created a dashboard for operations-style fraud monitoring.

## Architecture

```text
User
  -> Transaction Request
  -> Validation Layer
  -> Fraud Detection Engine
  -> Risk Score
  -> Approve / Block
  -> SQLite Database
  -> Monitoring Dashboard
```

## Database Tables

### Users

- user_id
- name
- wallet_balance
- device_id
- location

### Transactions

- transaction_id
- sender_id
- receiver_id
- amount
- transaction_time
- location
- device_id
- status
- risk_level
- fraud_score
- reason_codes

### Alerts

- alert_id
- transaction_id
- severity
- message
- created_at

## Demo Scenarios

Try these from the dashboard:

- Normal transfer: `₹2,000` from the user's regular city and device.
- High amount transfer: `₹150,000`.
- Odd-hour transaction: set the time to late night or early morning.
- Unknown device: change the sender device ID.
- Unusual location: choose a city different from the sender's home location.
- Velocity risk: submit several transactions quickly for the same sender.

## Resume Description

Developed a real-time fintech transaction monitoring and fraud detection system inspired by digital payment platforms. Built a transaction pipeline supporting money transfers, wallet management, fraud risk scoring, and suspicious activity detection using a hybrid rule-based and machine-learning model.

Implemented transaction analytics, behavioral pattern analysis, transaction velocity checks, geo-location detection, and real-time fraud prediction to identify high-risk financial activities before money movement.

## Project Files

- `app.py`: HTTP server, REST API, transaction workflow.
- `database.py`: SQLite schema and demo seed data.
- `fraud_model.py`: trainable logistic regression model and fraud rules.
- `static/index.html`: dashboard UI.
- `static/styles.css`: dashboard styling.
- `static/app.js`: frontend logic and API integration.
