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
        throw new Error(body.message || "Operación no completada");
    }
    return body;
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
        const username = $("username").value.trim();
        const password = $("password").value;
        const session = await api("/api/login", {
            method: "POST",
            body: JSON.stringify({ username, password })
        });
        token = session.token;
        $("loginView").hidden = true;
        $("bankApp").hidden = false;
    }
    catch (error) {
        setStatus("loginStatus", error.message, "error");
    }
}
async function logout() {
    try {
        await api("/api/logout", { method: "POST", body: "{}" });
    }
    finally {
        token = "";
        $("bankApp").hidden = true;
        $("loginView").hidden = false;
        setStatus("loginStatus");
    }
}
const labels = {
    inicio: { title: "Inicio", text: "Resumen general de la banca ficticia." },
    cuentas: { title: "Cuentas", text: "Consulta las cuentas y saldos simulados." },
    tarjetas: { title: "Tarjetas", text: "Gestión visual de tarjetas de prueba." },
    movimientos: { title: "Movimientos", text: "Historial de operaciones ficticias." },
    transferencias: { title: "Transferencias", text: "Simulación de transferencias entre cuentas dummy." },
    pagos: { title: "Pagos y recargas", text: "Módulo de pagos ficticios." },
    beneficiarios: { title: "Beneficiarios", text: "Beneficiarios de demostración." },
    programados: { title: "Programados", text: "Pagos programados en entorno local." },
    metas: { title: "Metas de ahorro", text: "Metas de ahorro para pruebas visuales." },
    seguridad: { title: "Seguridad", text: "Opciones de seguridad del entorno demo." },
    ayuda: { title: "Centro de ayuda", text: "Centro de ayuda ficticio para probar navegación." }
};
async function showPage(page) {
    document.querySelectorAll(".nav-item").forEach(item => item.classList.remove("active"));
    const selected = document.querySelector(`.nav-item[data-page="${page}"]`);
    selected?.classList.add("active");
    const title = labels[page]?.title ?? "Préstamos";
    $("pageTitle").textContent = title;
    $("breadcrumbTitle").textContent = title;
    if (page === "prestamos") {
        $("prestamosView").classList.add("active");
        $("genericView").classList.remove("active");
        return;
    }
    $("prestamosView").classList.remove("active");
    $("genericView").classList.add("active");
    $("genericTitle").textContent = title;
    $("genericText").textContent = labels[page]?.text ?? "Módulo disponible dentro del entorno de prueba.";
    await renderModule(page);
}
function clearModule() {
    $("moduleContent").replaceChildren();
}
async function renderModule(page) {
    clearModule();
    const content = $("moduleContent");
    try {
        if (page === "inicio") {
            const dashboard = await api("/api/dashboard");
            content.innerHTML = `
        <div class="module-grid">
          <div class="module-item"><strong>Saldo principal</strong>${dashboard.account ? formatMoney(dashboard.account.balance) : "$0.00"}</div>
          <div class="module-item"><strong>Movimientos</strong>${dashboard.transaction_count}</div>
          <div class="module-item"><strong>Moneda</strong>${dashboard.account?.currency ?? "USD"}</div>
        </div>`;
            return;
        }
        if (page === "cuentas") {
            const data = await api("/api/accounts");
            content.innerHTML = `<div class="module-grid">${data.accounts.map(account => `<div class="module-item"><strong>${escapeHtml(account.name)}</strong>${escapeHtml(account.id)}<br>${formatMoney(account.balance)} ${escapeHtml(account.currency)}</div>`).join("")}</div>`;
            return;
        }
        if (page === "tarjetas") {
            const data = await api("/api/cards");
            content.innerHTML = `<div class="module-grid">${data.cards.map(card => `<div class="module-item"><strong>${escapeHtml(card.name)}</strong>${escapeHtml(card.masked_number)}<br>${escapeHtml(card.card_type)} · <span class="card-status">${escapeHtml(card.status)}</span>
          <button class="secondary-button card-toggle" type="button" data-card="${card.id}">${card.status === "Activa" ? "Bloquear" : "Activar"}</button></div>`).join("")}</div><div id="moduleStatus" class="status" role="status"></div>`;
            content.querySelectorAll(".card-toggle").forEach(button => {
                button.addEventListener("click", async () => {
                    try {
                        const result = await api(`/api/cards/${button.dataset.card}/toggle`, { method: "POST", body: "{}" });
                        const item = button.closest(".module-item");
                        if (item) {
                            item.querySelector(".card-status").textContent = result.status;
                            button.textContent = result.status === "Activa" ? "Bloquear" : "Activar";
                        }
                        button.disabled = false;
                        setStatus("moduleStatus", result.message, "success");
                    }
                    catch (error) {
                        setStatus("moduleStatus", error.message, "error");
                    }
                });
            });
            return;
        }
        if (page === "pagos") {
            const data = await api("/api/pagos");
            content.innerHTML = `<div class="module-grid">${data.payments.map(payment => `<div class="module-item"><strong>${escapeHtml(payment.service_name)}</strong>${formatMoney(payment.amount)} · ${escapeHtml(payment.status)}</div>`).join("") || '<div class="module-item"><strong>Sin pagos</strong>No hay recargas registradas.</div>'}</div>
      <form id="paymentForm" class="module-form">
        <div><label for="paymentService">Servicio</label><input id="paymentService" value="Recarga eléctrica dummy" required></div>
        <div><label for="paymentAmount">Monto</label><input id="paymentAmount" type="number" min="0.01" step="0.01" value="25" required></div>
        <button class="primary-button compact" type="submit">Pagar</button>
      </form>
      <div id="moduleStatus" class="status" role="status"></div>`;
            $("paymentForm").addEventListener("submit", async (event) => {
                event.preventDefault();
                try {
                    const result = await api("/api/pagos", {
                        method: "POST",
                        body: JSON.stringify({
                            service_name: $("paymentService").value,
                            amount: Number($("paymentAmount").value)
                        })
                    });
                    setStatus("moduleStatus", result.message, "success");
                    await renderModule("pagos");
                }
                catch (error) {
                    setStatus("moduleStatus", error.message, "error");
                }
            });
            return;
        }
        if (page === "seguridad") {
            const data = await api("/api/security");
            content.innerHTML = `
        <div class="module-grid">
          <div class="module-item"><strong>Autenticación adicional</strong>${data.two_factor ? "Activada" : "Desactivada"}</div>
          <div class="module-item"><strong>Tiempo de sesión</strong>${data.session_timeout_minutes} minutos</div>
          <div class="module-item"><strong>Dispositivos confiables</strong>${data.trusted_devices}</div>
          <div class="module-item"><strong>Último acceso</strong>${data.last_login}</div>
        </div>`;
            return;
        }
        if (page === "movimientos") {
            const data = await api("/api/transactions");
            content.innerHTML = data.transactions.length
                ? `<div class="module-grid">${data.transactions.map(transaction => `<div class="module-item"><strong>${escapeHtml(transaction.counterparty)}</strong>${formatMoney(transaction.amount)} · ${escapeHtml(transaction.status)}<br>${escapeHtml(transaction.note || "Sin nota")}</div>`).join("")}</div>`
                : `<div class="module-item"><strong>Sin movimientos</strong>Realiza una transferencia ficticia para generar actividad.</div>`;
            return;
        }
        if (page === "transferencias") {
            const data = await api("/api/accounts");
            content.innerHTML = `
        <form id="moduleTransferForm" class="module-form">
          <div><label for="moduleRecipient">Cuenta destino</label><select id="moduleRecipient">${data.accounts.map(account => account.id === "QA-1001" ? "" : `<option value="${account.id}">${account.name} · ${account.id}</option>`).join("")}</select></div>
          <div><label for="moduleAmount">Monto</label><input id="moduleAmount" type="number" min="0.01" step="0.01" value="25.00"></div>
          <div><label for="moduleNote">Nota</label><input id="moduleNote" value="Prueba de transferencia"></div>
          <button class="primary-button compact" type="submit">Transferir</button>
        </form>
        <div id="moduleStatus" class="status" role="status" aria-live="polite"></div>`;
            $("moduleTransferForm").addEventListener("submit", async (event) => {
                event.preventDefault();
                try {
                    const result = await api("/api/transfers", {
                        method: "POST",
                        body: JSON.stringify({
                            recipient: $("moduleRecipient").value,
                            amount: Number($("moduleAmount").value),
                            note: $("moduleNote").value,
                            idempotency_key: crypto.randomUUID()
                        })
                    });
                    setStatus("moduleStatus", result.message, "success");
                }
                catch (error) {
                    setStatus("moduleStatus", error.message, "error");
                }
            });
            return;
        }
        if (page === "beneficiarios") {
            const data = await api("/api/beneficiaries");
            content.innerHTML = `<div class="module-grid">${data.beneficiaries.map(item => `<div class="module-item"><strong>${escapeHtml(item.name)}</strong>${escapeHtml(item.account_number)}<br>${escapeHtml(item.bank_name)}</div>`).join("")}</div>
      <form id="beneficiaryForm" class="module-form">
        <div><label for="beneficiaryName">Nombre</label><input id="beneficiaryName" required></div>
        <div><label for="beneficiaryAccount">Cuenta</label><input id="beneficiaryAccount" required></div>
        <button class="primary-button compact" type="submit">Agregar</button>
      </form>
      <div id="moduleStatus" class="status" role="status"></div>`;
            $("beneficiaryForm").addEventListener("submit", async (event) => {
                event.preventDefault();
                try {
                    const result = await api("/api/beneficiaries", {
                        method: "POST",
                        body: JSON.stringify({
                            name: $("beneficiaryName").value,
                            account_number: $("beneficiaryAccount").value
                        })
                    });
                    setStatus("moduleStatus", result.message, "success");
                    await renderModule("beneficiarios");
                }
                catch (error) {
                    setStatus("moduleStatus", error.message, "error");
                }
            });
            return;
        }
        if (page === "metas") {
            const data = await api("/api/savings-goals");
            content.innerHTML = `<div class="module-grid">${data.goals.map(goal => `<div class="module-item"><strong>${escapeHtml(goal.name)}</strong>${formatMoney(goal.saved)} de ${formatMoney(goal.target)}</div>`).join("")}</div>
      <form id="goalForm" class="module-form">
        <div><label for="goalName">Meta</label><input id="goalName" required></div>
        <div><label for="goalTarget">Objetivo</label><input id="goalTarget" type="number" min="1" step="1" value="1000" required></div>
        <button class="primary-button compact" type="submit">Crear meta</button>
      </form>
      <div id="moduleStatus" class="status" role="status"></div>`;
            $("goalForm").addEventListener("submit", async (event) => {
                event.preventDefault();
                try {
                    const result = await api("/api/savings-goals", {
                        method: "POST",
                        body: JSON.stringify({
                            name: $("goalName").value,
                            target: Number($("goalTarget").value)
                        })
                    });
                    setStatus("moduleStatus", result.message, "success");
                    await renderModule("metas");
                }
                catch (error) {
                    setStatus("moduleStatus", error.message, "error");
                }
            });
            return;
        }
        if (page === "programados") {
            const data = await api("/api/scheduled");
            content.innerHTML = `<div class="module-grid">${data.scheduled.map(item => `<div class="module-item"><strong>${escapeHtml(item.name)}</strong>${formatMoney(item.amount)} · ${escapeHtml(item.execute_on)}<br>${escapeHtml(item.status)}</div>`).join("")}</div>
      <form id="scheduledForm" class="module-form">
        <div><label for="scheduledName">Descripción</label><input id="scheduledName" required></div>
        <div><label for="scheduledAmount">Monto</label><input id="scheduledAmount" type="number" min="0.01" step="0.01" value="25" required></div>
        <div><label for="scheduledDate">Fecha</label><input id="scheduledDate" type="date" required></div>
        <button class="primary-button compact" type="submit">Programar</button>
      </form>
      <div id="moduleStatus" class="status" role="status"></div>`;
            $("scheduledForm").addEventListener("submit", async (event) => {
                event.preventDefault();
                try {
                    const result = await api("/api/scheduled", {
                        method: "POST",
                        body: JSON.stringify({
                            name: $("scheduledName").value,
                            amount: Number($("scheduledAmount").value),
                            execute_on: $("scheduledDate").value
                        })
                    });
                    setStatus("moduleStatus", result.message, "success");
                    await renderModule("programados");
                }
                catch (error) {
                    setStatus("moduleStatus", error.message, "error");
                }
            });
            return;
        }
        content.innerHTML = `<div class="module-item"><strong>Entorno seguro</strong>Este módulo está disponible para demostrar navegación y estados de interfaz sin datos reales.</div>`;
    }
    catch (error) {
        content.innerHTML = `<div class="module-item"><strong>No disponible</strong>${error.message}</div>`;
    }
}
function formatMoney(amount) {
    return new Intl.NumberFormat("es-DO", {
        style: "currency",
        currency: "USD"
    }).format(amount);
}
function escapeHtml(value) {
    return value.replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\"": "&quot;",
        "'": "&#039;"
    })[character] ?? character);
}
function openLoanDialog() {
    $("loanDialog").showModal();
}
function closeLoanDialog() {
    $("loanDialog").close();
}
async function calculateLoan(event) {
    event.preventDefault();
    const amount = Number($("loanAmount").value);
    const months = Number($("loanMonths").value);
    if (!Number.isFinite(amount) || amount < 500 || amount > 100000)
        return;
    const annualRate = 0.18;
    const monthlyRate = annualRate / 12;
    const monthly = amount * monthlyRate * Math.pow(1 + monthlyRate, months)
        / (Math.pow(1 + monthlyRate, months) - 1);
    $("monthlyPayment").textContent = formatMoney(monthly);
    $("loanTerm").textContent = `${months} meses`;
    $("loanTotal").textContent = formatMoney(monthly * months);
    $("loanResults").hidden = false;
    closeLoanDialog();
}
function setCurrentDate() {
    const date = new Intl.DateTimeFormat("es-DO", {
        day: "numeric",
        month: "long",
        year: "numeric"
    }).format(new Date());
    $("currentDate").textContent = date;
}
$("loginForm").addEventListener("submit", login);
$("logoutButton").addEventListener("click", logout);
$("topLogoutButton").addEventListener("click", logout);
$("simulateLoanButton").addEventListener("click", openLoanDialog);
$("closeLoanDialog").addEventListener("click", closeLoanDialog);
$("cancelLoan").addEventListener("click", closeLoanDialog);
$("loanForm").addEventListener("submit", calculateLoan);
$("genericButton").addEventListener("click", () => showPage("prestamos"));
document.querySelectorAll(".nav-item").forEach(item => {
    item.addEventListener("click", () => showPage(item.dataset.page ?? "prestamos"));
});
setCurrentDate();
