import { apiRequest, clearSession } from "./api.js";
import { createCell, formatDate, statusTone } from "./admin-ui.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const priorityList = document.querySelector("#priority-list");
const flowRows = document.querySelector("#flow-rows");
const dashboardStatus = document.querySelector("#dashboard-status");
const logoutButton = document.querySelector("#logout-button");
const completedStates = new Set(["Concluído", "Entregue"]);

logoutButton.addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

function setMetric(id, value) {
    document.querySelector(`#${id}`).textContent = String(value);
}

function renderWorks(works) {
    const activeWorks = works.filter((work) => !completedStates.has(work.estado));
    const orderedWorks = [...activeWorks].sort((a, b) => {
        if (!a.data_limite) return 1;
        if (!b.data_limite) return -1;
        return a.data_limite.localeCompare(b.data_limite);
    });

    priorityList.replaceChildren();
    if (orderedWorks.length === 0) {
        const empty = document.createElement("p");
        empty.className = "table-placeholder";
        empty.textContent = "Não há trabalhos ativos por acompanhar.";
        priorityList.append(empty);
    } else {
        orderedWorks.slice(0, 4).forEach((work, index) => {
            const item = document.createElement("article");
            item.className = `priority-item${index < 2 ? " priority-urgent" : ""}`;

            const marker = document.createElement("span");
            marker.className = "priority-item-marker";
            marker.textContent = index < 2 ? "!" : "i";

            const patient = document.createElement("div");
            patient.className = "priority-patient";
            patient.innerHTML = `<strong>${work.paciente_nome || "Paciente"}</strong><span>#PT ${String(work.id).padStart(4, "0")} · ${work.tipo_trabalho_nome || work.natureza || "Trabalho"}</span>`;

            const dentist = document.createElement("div");
            dentist.className = "priority-dentist";
            dentist.innerHTML = `<span>Médico responsável</span><strong>${work.medico_nome || "Por definir"}</strong>`;

            const stateWrap = document.createElement("div");
            stateWrap.className = "priority-state";
            const badge = document.createElement("span");
            badge.className = `status-pill ${statusTone(work.estado)}`;
            badge.textContent = work.estado;
            stateWrap.append(badge);

            const deadline = document.createElement("div");
            deadline.className = "priority-deadline";
            deadline.innerHTML = `<strong>${formatDate(work.data_limite)}</strong><span>${work.data_limite ? "Prazo" : "Sem prazo"}</span>`;

            const arrow = document.createElement("span");
            arrow.className = "priority-arrow";
            arrow.textContent = "›";
            item.append(marker, patient, dentist, stateWrap, deadline, arrow);
            priorityList.append(item);
        });
    }

    flowRows.replaceChildren();
    if (orderedWorks.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Não há trabalhos ativos.", "table-placeholder");
        cell.colSpan = 6;
        row.append(cell);
        flowRows.append(row);
        return;
    }

    orderedWorks.slice(0, 8).forEach((work) => {
        const row = document.createElement("tr");
        row.className = "flow-row";
        row.append(
            createCell(`#${work.id} · ${work.paciente_nome || "Paciente"}`, "flow-patient"),
            createCell(work.tipo_trabalho_nome || work.natureza),
            createCell(work.medico_nome || "Por definir"),
        );

        const stateCell = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = `status-pill ${statusTone(work.estado)}`;
        badge.textContent = work.estado;
        stateCell.append(badge);
        row.append(
            stateCell,
            createCell(formatDate(work.data_limite)),
            createCell("›", "flow-arrow"),
        );
        flowRows.append(row);
    });
}

function renderReception(orders) {
    document.querySelector("#dashboard-subtitle").textContent =
        `${orders.length} ${orders.length === 1 ? "pedido aguarda análise" : "pedidos aguardam análise"} · dados atualizados agora`;
    document.querySelector("#metric-pending-caption").textContent =
        orders.length === 0 ? "Nenhum pedido por aceitar" : "Atualizado em tempo real";
}

async function loadDashboard() {
    try {
        const user = await apiRequest("/api/v1/auth/me/");
        if (!hasCapability(user, "criar_trabalhos")) {
            clearSession();
            window.location.replace("/");
            return;
        }

        configureStaffArea(user);
        const canAccessReception = hasCapability(user, "rececao_trabalhos");
        const [works, orders] = await Promise.all([
            apiRequest("/api/v1/trabalhos/"),
            canAccessReception
                ? apiRequest("/api/v1/encomendas/rececao/")
                : Promise.resolve([]),
        ]);

        document.querySelector("#sidebar-email").textContent = user.email;
        document.querySelector("#sidebar-name").textContent = user.nome || "Colaborador";
        const firstName = (user.nome || "Colaborador").trim().split(/\s+/)[0];
        const hour = new Date().getHours();
        const greeting = hour < 12 ? "Bom dia" : hour < 20 ? "Boa tarde" : "Boa noite";
        document.querySelector("#dashboard-greeting").textContent = `${greeting}, ${firstName}.`;

        const production = works.filter((work) =>
            ["Por Iniciar", "Em Processamento"].includes(work.estado),
        ).length;
        const standby = works.filter((work) => work.estado === "Em Espera").length;
        const completed = works.filter((work) => completedStates.has(work.estado)).length;

        setMetric("metric-pending", canAccessReception ? orders.length : "—");
        setMetric("metric-production", production);
        setMetric("metric-standby", standby);
        setMetric("metric-completed", completed);
        document.querySelector("#metric-production-caption").textContent =
            production === 1 ? "1 trabalho em curso" : `${production} trabalhos em curso`;
        document.querySelector("#metric-waiting-caption").textContent =
            standby === 1 ? "1 trabalho em espera" : `${standby} trabalhos em espera`;
        document.querySelector("#metric-completed-caption").textContent =
            completed === 1 ? "1 trabalho concluído" : `${completed} trabalhos concluídos`;

        renderWorks(works);
        if (canAccessReception) {
            renderReception(orders);
        } else {
            document.querySelector("#dashboard-subtitle").textContent =
                "Resumo dos trabalhos disponíveis para as suas capacidades.";
            document.querySelector("#metric-pending-caption").textContent =
                "Acesso à receção não delegado";
        }
        dashboardStatus.textContent = "";
    } catch (error) {
        dashboardStatus.textContent = error.message || "Não foi possível carregar os dados.";
        dashboardStatus.classList.add("dashboard-status-error");
        priorityList.replaceChildren();
        flowRows.replaceChildren();
    }
}

loadDashboard();
