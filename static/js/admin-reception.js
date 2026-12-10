import { apiRequest, clearSession } from "./api.js";
import { createCell, formatDate, statusTone } from "./admin-ui.js";
import { configureStaffArea } from "./staff-area.js?v=20261210-0001";

const receptionRows = document.querySelector("#reception-rows");
const searchInput = document.querySelector("#reception-search");
const statusMessage = document.querySelector("#reception-status");
const refreshButton = document.querySelector("#refresh-reception");
let orders = [];

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

function renderOrders() {
    const searchTerm = searchInput.value.trim().toLocaleLowerCase("pt-PT");
    const filteredOrders = orders.filter((order) => {
        const searchableText = [
            order.id,
            order.paciente_nome,
            order.cliente_nome,
            order.tipo_trabalho,
            ...(order.materiais || []),
        ].filter(Boolean).join(" ").toLocaleLowerCase("pt-PT");
        return !searchTerm || searchableText.includes(searchTerm);
    });

    document.querySelector("#reception-count").textContent =
        `${filteredOrders.length} de ${orders.length} ${orders.length === 1 ? "pedido" : "pedidos"}`;
    statusMessage.textContent = searchTerm
        ? `${filteredOrders.length} resultados encontrados.`
        : `${orders.length} ${orders.length === 1 ? "pedido aguarda análise." : "pedidos aguardam análise."}`;
    receptionRows.replaceChildren();

    if (filteredOrders.length === 0) {
        const row = document.createElement("tr");
        const message = orders.length === 0
            ? "Não existem trabalhos a aguardar receção."
            : "Nenhum pedido corresponde à pesquisa.";
        const cell = createCell(message, "table-placeholder");
        cell.colSpan = 9;
        row.append(cell);
        receptionRows.append(row);
        return;
    }

    for (const order of filteredOrders) {
        const row = document.createElement("tr");
        row.append(
            createCell(`#${order.id}`, "work-id"),
            createCell(order.paciente_nome),
            createCell(order.cliente_nome),
            createCell(order.tipo_trabalho),
            createCell((order.materiais || []).join(", ")),
            createCell(formatDate(order.data_criacao?.slice(0, 10), "Sem registo")),
        );

        const stateCell = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = `status-pill ${statusTone(order.estado)}`;
        badge.textContent = order.estado || "Sem estado";
        stateCell.append(badge);
        row.append(stateCell);

        const detailsCell = document.createElement("td");
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "Ver pedido";
        details.append(summary);
        const detailsText = [
            `Natureza: ${order.natureza || "Não indicada"}`,
            `Cor: ${order.cor || "Não indicada"}`,
            `Dentes: ${(order.dentes || []).join(", ") || "Não indicados"}`,
            `Próxima consulta: ${formatDate(order.data_proxima_consulta, "Sem data")}`,
            `Prazo de entrega: ${formatDate(order.data_limite, "Sem prazo")}`,
            `Observações: ${order.observacoes || "Sem observações"}`,
        ];
        detailsText.forEach((text) => {
            const detail = document.createElement("p");
            detail.textContent = text;
            details.append(detail);
        });
        detailsCell.append(details);
        row.append(detailsCell);

        const actionCell = document.createElement("td");
        if (order.trabalho_id) {
            const acceptButton = document.createElement("button");
            acceptButton.className = "btn btn-outline-gold btn-sm";
            acceptButton.type = "button";
            acceptButton.textContent = "Aceitar pedido";
            acceptButton.addEventListener("click", () => acceptOrder(order, acceptButton));
            actionCell.append(acceptButton);
        } else {
            actionCell.textContent = "Sem detalhe de trabalho";
        }
        row.append(actionCell);
        receptionRows.append(row);
    }
}

async function acceptOrder(order, button) {
    button.disabled = true;
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = `A aceitar o pedido #${order.id}…`;
    try {
        await apiRequest(`/api/v1/encomendas/rececao/${order.id}/aceitar/`, {
            method: "POST",
        });
        await loadReception();
    } catch (error) {
        button.disabled = false;
        statusMessage.textContent = error.message || "Não foi possível aceitar o pedido.";
        statusMessage.classList.add("dashboard-status-error");
    }
}

async function loadReception() {
    refreshButton.disabled = true;
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A carregar pedidos…";

    try {
        const user = await apiRequest("/api/v1/auth/me/");
        const canAccessReception = user.perfil === "administrador"
            || (user.perfil === "colaborador"
                && user.permissoes?.includes("rececao_trabalhos"));
        if (!canAccessReception) {
            if (user.perfil === "colaborador") {
                window.location.replace("/colaborador/");
            } else {
                clearSession();
                window.location.replace("/");
            }
            return;
        }

        configureStaffArea(user);
        document.querySelector("#sidebar-email").textContent = user.email;
        const result = await apiRequest("/api/v1/encomendas/rececao/");
        orders = result;
        renderOrders();
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível carregar os pedidos.";
        statusMessage.classList.add("dashboard-status-error");
        receptionRows.replaceChildren();
    } finally {
        refreshButton.disabled = false;
    }
}

searchInput.addEventListener("input", renderOrders);
refreshButton.addEventListener("click", loadReception);

loadReception();
