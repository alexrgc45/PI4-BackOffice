import { apiRequest, clearSession } from "./api.js";
import { createCell, formatDate } from "./admin-ui.js";

const workRows = document.querySelector("#work-rows");
const receptionList = document.querySelector("#reception-list");
const dashboardStatus = document.querySelector("#dashboard-status");
const logoutButton = document.querySelector("#logout-button");

const completedStates = new Set(["concluido", "entregue"]);
const productionStates = new Set([
    "por iniciar",
    "em processamento",
    "em prova",
    "em progresso",
    "em producao",
]);
const standbyStates = new Set(["em espera", "em standby"]);
let dashboardRequestInProgress = false;

function normalizeState(state) {
    return String(state || "")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/[_-]+/g, " ")
        .trim()
        .toLocaleLowerCase("pt-PT");
}

function dashboardStatusTone(state) {
    const normalizedState = normalizeState(state);
    if (normalizedState === "em processamento" || normalizedState === "em progresso") {
        return "dashboard-work-processing";
    }
    if (normalizedState === "em prova") {
        return "dashboard-work-proof";
    }
    if (standbyStates.has(normalizedState)) {
        return "dashboard-work-waiting";
    }
    return completedStates.has(normalizedState)
        ? "dashboard-work-complete"
        : "dashboard-work-default";
}

logoutButton.addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

document.querySelector("#today-date").textContent = new Intl.DateTimeFormat("pt-PT", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
}).format(new Date());

function setMetric(id, value) {
    document.querySelector(`#${id}`).textContent = String(value);
}

function renderWorks(works) {
    workRows.replaceChildren();
    const activeWorks = works.filter(
        (work) => !completedStates.has(normalizeState(work.estado)),
    );
    document.querySelector("#work-count").textContent =
        `${activeWorks.length} ${activeWorks.length === 1 ? "trabalho ativo" : "trabalhos ativos"}`;
    document.querySelector("#work-summary").textContent =
        activeWorks.length === 0 ? "Não há trabalhos ativos por acompanhar." : "Ordenados pelo prazo de entrega mais próximo.";

    if (activeWorks.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Não há trabalhos ativos por acompanhar.", "table-placeholder");
        cell.colSpan = 5;
        row.append(cell);
        workRows.append(row);
        return;
    }

    const orderedWorks = [...activeWorks].sort((a, b) => {
        if (!a.data_limite) return 1;
        if (!b.data_limite) return -1;
        return a.data_limite.localeCompare(b.data_limite);
    });

    for (const work of orderedWorks.slice(0, 7)) {
        const row = document.createElement("tr");
        row.append(
            createCell(`#${work.id}`, "work-id"),
            createCell(work.paciente_nome),
            createCell(work.tipo_trabalho_nome || work.natureza),
        );

        const stateCell = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = `status-pill ${dashboardStatusTone(work.estado)}`;
        badge.textContent = work.estado;
        stateCell.append(badge);
        row.append(stateCell, createCell(formatDate(work.data_limite)));
        workRows.append(row);
    }
}

function renderReception(orders) {
    receptionList.replaceChildren();
    document.querySelector("#reception-summary").textContent =
        orders.length === 0
            ? "Não há pedidos a aguardar análise."
            : `${orders.length} ${orders.length === 1 ? "pedido aguarda" : "pedidos aguardam"} análise.`;

    if (orders.length === 0) {
        const empty = document.createElement("p");
        empty.className = "table-placeholder reception-empty";
        empty.textContent = "A fila de receção está em dia.";
        receptionList.append(empty);
        return;
    }

    for (const order of orders.slice(0, 5)) {
        const item = document.createElement("article");
        item.className = "reception-item";

        const top = document.createElement("div");
        top.className = "reception-item-top";
        const patient = document.createElement("strong");
        patient.textContent = order.paciente_nome;
        const id = document.createElement("span");
        id.textContent = `#${order.id}`;
        top.append(patient, id);

        const detail = document.createElement("p");
        detail.textContent = order.cliente_nome || "Clínica não identificada";
        const date = document.createElement("time");
        date.className = "reception-date";
        date.textContent = formatDate(order.data_criacao?.slice(0, 10));

        item.append(top, detail, date);
        receptionList.append(item);
    }
}

async function loadDashboard() {
    if (dashboardRequestInProgress || document.visibilityState === "hidden") {
        return;
    }

    dashboardRequestInProgress = true;

    try {
        const [user, works, orders] = await Promise.all([
            apiRequest("/api/v1/auth/me/"),
            apiRequest("/api/v1/trabalhos/", { cache: "no-store" }),
            apiRequest("/api/v1/encomendas/rececao/", { cache: "no-store" }),
        ]);

        if (user.perfil !== "administrador") {
            clearSession();
            window.location.replace("/");
            return;
        }

        document.querySelector("#sidebar-email").textContent = user.email;
        const production = works.filter((work) =>
            productionStates.has(normalizeState(work.estado)),
        ).length;
        const standby = works.filter((work) =>
            standbyStates.has(normalizeState(work.estado)),
        ).length;
        const completed = works.filter((work) =>
            completedStates.has(normalizeState(work.estado)),
        ).length;

        setMetric("metric-pending", orders.length);
        setMetric("metric-production", production);
        setMetric("metric-standby", standby);
        setMetric("metric-completed", completed);
        renderWorks(works);
        renderReception(orders);
        dashboardStatus.classList.remove("dashboard-status-error");
        dashboardStatus.textContent = "Dados atualizados a partir do sistema.";
    } catch (error) {
        dashboardStatus.textContent = error.message || "Não foi possível carregar os dados.";
        dashboardStatus.classList.add("dashboard-status-error");
        setMetric("metric-pending", "—");
        setMetric("metric-production", "—");
        setMetric("metric-standby", "—");
        setMetric("metric-completed", "—");
        workRows.replaceChildren();
        receptionList.replaceChildren();
    } finally {
        dashboardRequestInProgress = false;
    }
}

window.addEventListener("pageshow", loadDashboard);
document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
        loadDashboard();
    }
});
window.setInterval(() => {
    if (document.visibilityState === "visible") {
        loadDashboard();
    }
}, 30_000);

loadDashboard();
