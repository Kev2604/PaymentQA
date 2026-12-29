"use strict";
let token = "";
const $ = (id) => {
    const element = document.getElementById(id);
    if (!element)
        throw new Error(`Missing element: ${id}`);
    return element;
};
async function api(path, options = {}) {
    const headers = new Headers(options.headers);
    headers.set("Accept", "application/json");
    if (options.body)
        headers.set("Content-Type", "application/json");
    if (token)
        headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(path, { ...options, headers });
    const body = await response.json();
    if (!response.ok) {
        const error = body;
        throw new Error(error.message || "Operación no completada");
    }
    return body;
}
function formatMoney(amount, currency = "USD") {
    return new Intl.NumberFormat("es-DO", {
        style: "currency",
        currency
    }).format(amount);
}
function setStatus(id, message = "", kind = "") {
    const status = $(id);
    status.className = `status ${kind}`.trim();
    status.textContent = message;
}
async function login(event) {
    event.preventDefault();
    setStatus("loginStatus");
    try {
        const username = ($("username")).value.trim();
        const password = ($("password")).value;
        const session = await api("/api/login", {
            method: "POST",
            body: JSON.stringify({ username, password })
        });
        token = session.token;
        $("loginPanel").hidden = true;
        $("bankPanel").hidden = false;
        $("welcomeName").textContent = `Hola, ${session.name}`;
        await refreshDashboard();
    }
    catch (error) {
        setStatus("loginStatus", error.message, "error");
    }
}
async function refreshDashboard() {
    const accounts = await api("/api/accounts");
    const account = accounts.accounts.find(item => item.type === "checking") ?? accounts.accounts[0];
    if (!account)
        throw new Error("No hay cuentas disponibles");
    $("balanceValue").textContent = formatMoney(account.balance, account.currency);
    $("currencyValue").textContent = account.currency;
    const recipient = $("recipient");
    recipient.innerHTML = '<option value="">Selecciona una cuenta</option>';
    for (const candidate of accounts.accounts) {
        if (candidate.id === account.id)
            continue;
        const option = document.createElement("option");
        option.value = candidate.id;
        option.textContent = `${candidate.name} · ${candidate.id}`;
        recipient.append(option);
    }
    await refreshTransactions();
}
async function refreshTransactions() {
    const data = await api("/api/transactions");
    const list = $("transactionList");
    list.replaceChildren();
    if (data.transactions.length === 0) {
        const empty = document.createElement("p");
        empty.className = "muted";
        empty.textContent = "Todavía no hay movimientos.";
        list.append(empty);
        return;
    }
    for (const transaction of data.transactions) {
        const row = document.createElement("article");
        row.className = "transaction";
        const icon = document.createElement("div");
        icon.className = "transaction-icon";
        icon.textContent = transaction.direction === "credit" ? "↙" : "↗";
        const details = document.createElement("div");
        const name = document.createElement("div");
        name.className = "transaction-name";
        name.textContent = transaction.counterparty;
        const meta = document.createElement("div");
        meta.className = "transaction-meta";
        meta.textContent = `${new Date(transaction.created_at).toLocaleString("es-DO")} · ${transaction.status}${transaction.note ? ` · ${transaction.note}` : ""}`;
        details.append(name, meta);
        const amount = document.createElement("div");
        amount.className = `transaction-amount ${transaction.direction}`;
        amount.textContent = `${transaction.direction === "credit" ? "+" : "-"}${formatMoney(transaction.amount)}`;
        row.append(icon, details, amount);
        list.append(row);
    }
}
async function transfer(event) {
    event.preventDefault();
    setStatus("transferStatus");
    const recipient = $("recipient").value;
    const amountInput = $("amount");
    const amount = Number(amountInput.value);
    const note = $("note").value.trim();
    if (!recipient || !Number.isFinite(amount) || amount <= 0) {
        setStatus("transferStatus", "Selecciona una cuenta y un monto válido.", "error");
        return;
    }
    const button = $("transferButton");
    button.disabled = true;
    try {
        const result = await api("/api/transfers", {
            method: "POST",
            body: JSON.stringify({
                recipient,
                amount,
                note,
                idempotency_key: crypto.randomUUID()
            })
        });
        setStatus("transferStatus", result.message, "success");
        amountInput.value = "";
        $("note").value = "";
        await refreshDashboard();
    }
    catch (error) {
        setStatus("transferStatus", error.message, "error");
    }
    finally {
        button.disabled = false;
    }
}
async function logout() {
    try {
        await api("/api/logout", { method: "POST", body: "{}" });
    }
    finally {
        token = "";
        $("bankPanel").hidden = true;
        $("loginPanel").hidden = false;
        setStatus("loginStatus");
        $("password").value = "";
    }
}
$("loginForm").addEventListener("submit", login);
$("transferForm").addEventListener("submit", transfer);
$("logoutButton").addEventListener("click", logout);
$("refreshButton").addEventListener("click", () => refreshTransactions().catch(error => setStatus("transferStatus", error.message, "error")));
