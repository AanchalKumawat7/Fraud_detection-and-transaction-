const state = {
  users: [],
};

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

const form = document.querySelector("#transactionForm");
const senderSelect = document.querySelector("#senderSelect");
const receiverSelect = document.querySelector("#receiverSelect");
const locationInput = document.querySelector("#locationInput");
const deviceInput = document.querySelector("#deviceInput");
const resultMessage = document.querySelector("#resultMessage");
const liveRiskBox = document.querySelector("#liveRiskBox");
const liveRiskTitle = document.querySelector("#liveRiskTitle");
const liveRiskReasons = document.querySelector("#liveRiskReasons");
const riskTelemetry = document.querySelector("#riskTelemetry");
const otpForm = document.querySelector("#otpForm");
const otpMessage = document.querySelector("#otpMessage");
const otpTransactionInput = document.querySelector("#otpTransactionInput");
const navButtons = document.querySelectorAll(".nav-button");
const viewSections = document.querySelectorAll(".view");
const isFilePreview = window.location.protocol === "file:";
let previewTimer;

const demoSnapshot = {
  users: [
    { user_id: "USR-1001", name: "Aanchal Sharma", wallet_balance: 185000, device_id: "IPHONE-15-AAN", location: "Jaipur" },
    { user_id: "USR-1004", name: "Karan Singh", wallet_balance: 210000, device_id: "ONEPLUS-12-KAR", location: "Delhi" },
    { user_id: "USR-1003", name: "Priya Nair", wallet_balance: 64000, device_id: "SAMSUNG-S23-PRI", location: "Bengaluru" },
  ],
  analytics: {
    total_transactions: 6,
    approved: 4,
    blocked: 2,
    otp_required: 1,
    average_fraud_score: 0.37,
    heatmap: [
      { location: "Jaipur", risk_level: "LOW", count: 3, avg_score: 0.09 },
      { location: "Kolkata", risk_level: "HIGH", count: 1, avg_score: 0.93 },
      { location: "Pune", risk_level: "MEDIUM", count: 1, avg_score: 0.58 },
    ],
    alerts: [
      {
        transaction_id: "TXN-SEED-004",
        severity: "CRITICAL",
        message: "Blocked transaction with new device, new location, and high amount.",
      },
      {
        transaction_id: "TXN-SEED-006",
        severity: "CRITICAL",
        message: "Blocked amount spike above normal user behavior.",
      },
    ],
  },
  transactions: [
    {
      transaction_id: "TXN-DEMO-001",
      sender_name: "Aanchal Sharma",
      receiver_name: "Karan Singh",
      amount: 2500,
      status: "APPROVED",
      risk_level: "LOW",
      fraud_score: 0.08,
      reason_codes: ["NORMAL_BEHAVIOR"],
    },
    {
      transaction_id: "TXN-DEMO-002",
      sender_name: "Priya Nair",
      receiver_name: "Karan Singh",
      amount: 150000,
      status: "BLOCKED",
      risk_level: "HIGH",
      fraud_score: 0.95,
      reason_codes: ["HIGH_AMOUNT", "NEW_DEVICE", "UNUSUAL_LOCATION"],
    },
  ],
};

async function api(path, options = {}) {
  if (isFilePreview) {
    throw new Error("Open http://127.0.0.1:8000 for live transactions.");
  }
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function showView(viewName) {
  viewSections.forEach((section) => {
    section.classList.toggle("active", section.dataset.view === viewName);
  });
  navButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.viewTarget === viewName);
  });
}

function reasonsCell(reasonCodes) {
  let reasons = [];
  try {
    reasons = Array.isArray(reasonCodes) ? reasonCodes : JSON.parse(reasonCodes);
  } catch {
    reasons = [String(reasonCodes)];
  }
  return `<div class="reason-list">${reasons.map((reason) => `<span>${reason}</span>`).join("")}</div>`;
}

function renderUsers(users) {
  const selectedSender = senderSelect.value;
  const selectedReceiver = receiverSelect.value;
  const usersList = document.querySelector("#usersList");
  usersList.innerHTML = users
    .map(
      (user) => `
        <div class="user-row">
          <div>
            <strong>${user.name}</strong>
            <span>${user.location} | ${user.device_id}</span>
          </div>
          <div class="balance">${currency.format(user.wallet_balance)}</div>
        </div>
      `
    )
    .join("");

  const options = users.map((user) => `<option value="${user.user_id}">${user.name} (${user.user_id})</option>`).join("");
  senderSelect.innerHTML = options;
  receiverSelect.innerHTML = options;
  senderSelect.value = selectedSender || users[0]?.user_id || "";
  receiverSelect.value = selectedReceiver || users[1]?.user_id || users[0]?.user_id || "";
  if (senderSelect.value === receiverSelect.value && users.length > 1) {
    receiverSelect.value = users.find((user) => user.user_id !== senderSelect.value).user_id;
  }
}

function renderAnalytics(analytics) {
  document.querySelector("#totalTransactions").textContent = analytics.total_transactions;
  document.querySelector("#approvedTransactions").textContent = analytics.approved;
  document.querySelector("#blockedTransactions").textContent = analytics.blocked;
  document.querySelector("#otpTransactions").textContent = analytics.otp_required || 0;
  document.querySelector("#averageScore").textContent = Number(analytics.average_fraud_score).toFixed(2);

  const alertsList = document.querySelector("#alertsList");
  alertsList.innerHTML = analytics.alerts.length
    ? analytics.alerts
        .map(
          (alert) => `
            <div class="alert-row">
              <div>
                <strong>${alert.transaction_id}</strong>
                <span>${alert.message}</span>
              </div>
              <span class="tag ${alert.severity}">${alert.severity}</span>
            </div>
          `
        )
        .join("")
    : `<p class="result-message">No suspicious activity alerts yet.</p>`;
  renderHeatmap(analytics.heatmap || []);
}

function renderHeatmap(items) {
  const heatmapGrid = document.querySelector("#heatmapGrid");
  if (!heatmapGrid) return;
  heatmapGrid.innerHTML = items
    .map((item) => {
      const level = String(item.risk_level).toLowerCase();
      return `
        <div class="heat-cell ${level}">
          <span>${item.location} | ${item.risk_level}</span>
          <strong>${Number(item.avg_score).toFixed(2)}</strong>
          <span>${item.count} transactions</span>
        </div>
      `;
    })
    .join("");
}

function renderOtpQueue(items) {
  const otpList = document.querySelector("#otpList");
  if (!otpList) return;
  otpList.innerHTML = items.length
    ? items
        .map(
          (item) => `
            <button type="button" class="otp-card" data-otp-transaction="${item.transaction_id}">
              <span>${item.sender_name} -> ${item.receiver_name}</span>
              <strong>${item.transaction_id}</strong>
              <span>${currency.format(item.amount)} | score ${Number(item.fraud_score).toFixed(2)} | OTP ${item.otp_code}</span>
            </button>
          `
        )
        .join("")
    : `<p class="result-message">No pending OTP verifications.</p>`;

  document.querySelectorAll("[data-otp-transaction]").forEach((button) => {
    button.addEventListener("click", () => {
      otpTransactionInput.value = button.dataset.otpTransaction;
    });
  });
}

function renderTransactions(transactions) {
  const table = document.querySelector("#transactionsTable");
  table.innerHTML = transactions
    .map(
      (txn) => `
        <tr>
          <td>${txn.transaction_id}</td>
          <td>${txn.sender_name}</td>
          <td>${txn.receiver_name}</td>
          <td>${currency.format(txn.amount)}</td>
          <td><span class="tag ${txn.status}">${txn.status}</span></td>
          <td><span class="tag ${txn.risk_level}">${txn.risk_level}</span></td>
          <td>${Number(txn.fraud_score).toFixed(2)}</td>
          <td>${reasonsCell(txn.reason_codes)}</td>
        </tr>
      `
    )
    .join("");
}

function syncSenderDefaults() {
  const user = state.users.find((candidate) => candidate.user_id === senderSelect.value);
  if (!user) return;
  locationInput.value = user.location;
  deviceInput.value = user.device_id;
  scheduleRiskPreview();
}

async function refresh() {
  if (isFilePreview) {
    renderOfflineDemo();
    return;
  }
  const [users, analytics, transactions, otps] = await Promise.all([
    api("/api/users"),
    api("/api/analytics"),
    api("/api/transactions?limit=40"),
    api("/api/otp"),
  ]);
  state.users = users;
  renderUsers(users);
  renderAnalytics(analytics);
  renderTransactions(transactions);
  renderOtpQueue(otps);
  scheduleRiskPreview();
}

function renderOfflineDemo() {
  state.users = demoSnapshot.users;
  renderUsers(demoSnapshot.users);
  renderAnalytics(demoSnapshot.analytics);
  renderTransactions(demoSnapshot.transactions);
  renderOtpQueue([]);
  liveRiskBox.className = "risk-box medium";
  liveRiskTitle.textContent = "Preview Mode";
  liveRiskReasons.textContent = "LOCALHOST_REQUIRED";
  resultMessage.textContent = "Run python3 app.py and open http://127.0.0.1:8000.";
}

function payloadFromForm() {
  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());
  payload.amount = Number(payload.amount);
  if (!payload.transaction_time) {
    delete payload.transaction_time;
  }
  return payload;
}

function setLiveRisk(result) {
  const level = result.risk_level.toLowerCase();
  liveRiskBox.className = `risk-box ${level}`;
  liveRiskTitle.textContent = `${result.risk_level} | ${Number(result.fraud_score).toFixed(2)} | ${result.decision}`;
  liveRiskReasons.textContent = result.reason_codes.join(", ");
  document.querySelector("#riskPreview").textContent = `${result.risk_level} ${Number(result.fraud_score).toFixed(2)}`;
  renderTelemetry(result);
}

function renderTelemetry(result) {
  const modelScores = result.model_scores || {};
  const signalScores = result.signal_scores || {};
  const cards = [
    ["Random Forest", modelScores.random_forest],
    ["XGBoost", modelScores.xgboost],
    ["Rules", modelScores.rules],
    ["Device Trust", signalScores.device_trust],
    ["Geo Risk", signalScores.geo_risk],
    ["Velocity", signalScores.velocity],
    ["Behavior", signalScores.behavioral],
  ];
  riskTelemetry.innerHTML = cards
    .filter(([, value]) => value !== undefined && value !== null)
    .map(
      ([label, value]) => `
        <div class="telemetry-card">
          <span>${label}</span>
          <strong>${Number(value).toFixed(2)}</strong>
        </div>
      `
    )
    .join("");
}

function scheduleRiskPreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(runRiskPreview, 250);
}

async function runRiskPreview() {
  try {
    liveRiskBox.className = "risk-box loading";
    liveRiskTitle.textContent = "Checking...";
    liveRiskReasons.textContent = "SCORING";
    const result = await api("/api/risk-preview", {
      method: "POST",
      body: JSON.stringify(payloadFromForm()),
    });
    setLiveRisk(result);
  } catch (error) {
    liveRiskBox.className = "risk-box high";
    liveRiskTitle.textContent = "Cannot preview";
    liveRiskReasons.textContent = error.message;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (isFilePreview) {
    resultMessage.textContent = "Open http://127.0.0.1:8000 to submit transactions.";
    return;
  }
  resultMessage.textContent = "Processing transaction...";
  const payload = payloadFromForm();

  try {
    const result = await api("/api/transactions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    document.querySelector("#riskPreview").textContent = `${result.risk_level} | ${result.fraud_score.toFixed(2)}`;
    setLiveRisk({ ...result, decision: result.status });
    resultMessage.textContent = `${result.message}: ${result.transaction_id} (${result.reason_codes.join(", ")})`;
    if (result.status === "OTP_VERIFICATION") {
      otpTransactionInput.value = result.transaction_id;
      showView("otp");
    }
    await refresh();
  } catch (error) {
    resultMessage.textContent = error.message;
  }
});

senderSelect.addEventListener("change", syncSenderDefaults);
receiverSelect.addEventListener("change", scheduleRiskPreview);
form.amount.addEventListener("input", scheduleRiskPreview);
form.transaction_time.addEventListener("input", scheduleRiskPreview);
locationInput.addEventListener("input", scheduleRiskPreview);
deviceInput.addEventListener("input", scheduleRiskPreview);

document.querySelector("#resetButton").addEventListener("click", async () => {
  if (isFilePreview) {
    resultMessage.textContent = "Reset is available on http://127.0.0.1:8000.";
    return;
  }
  await api("/api/reset", { method: "POST", body: "{}" });
  resultMessage.textContent = "Demo data reset.";
  await refresh();
});

otpForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (isFilePreview) {
    otpMessage.textContent = "Open http://127.0.0.1:8000 to verify OTP.";
    return;
  }
  const payload = Object.fromEntries(new FormData(otpForm).entries());
  try {
    const result = await api("/api/otp/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    otpMessage.textContent = result.message;
    await refresh();
  } catch (error) {
    otpMessage.textContent = error.message;
  }
});

document.querySelectorAll("[data-scenario]").forEach((button) => {
  button.addEventListener("click", () => {
    const scenario = button.dataset.scenario;
    const sender = state.users.find((user) => user.user_id === senderSelect.value);
    if (!sender) return;

    locationInput.value = sender.location;
    deviceInput.value = sender.device_id;
    form.amount.value = 2500;

    if (scenario === "highAmount") {
      form.amount.value = 150000;
    }
    if (scenario === "newDevice") {
      deviceInput.value = "UNKNOWN-DEVICE-" + Math.floor(Math.random() * 900 + 100);
    }
    if (scenario === "geoRisk") {
      locationInput.value = sender.location === "Jaipur" ? "Kolkata" : "Jaipur";
    }
    scheduleRiskPreview();
  });
});

document.querySelectorAll("[data-view-target]").forEach((button) => {
  button.addEventListener("click", () => {
    showView(button.dataset.viewTarget);
  });
});

showView("overview");

refresh().catch((error) => {
  resultMessage.textContent = error.message;
});
