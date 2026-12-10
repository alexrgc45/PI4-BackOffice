import { apiRequest, clearSession } from "./api.js";
import { createCell } from "./admin-ui.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const CAPABILITIES = [
    {
        code: "criar_trabalhos",
        icon: "▦",
        label: "Usar a visão geral e criar trabalhos",
        description: "Aceder ao painel geral e criar novos trabalhos.",
    },
    {
        code: "gerir_trabalhos",
        icon: "▤",
        label: "Gerir trabalhos de todos os clientes",
        description: "Consultar trabalhos concluídos e gerir trabalhos de toda a equipa.",
    },
    {
        code: "historico_equipa",
        icon: "◷",
        label: "Consultar histórico de toda a equipa",
        description: "Consultar trabalhos concluídos por todos os colaboradores.",
    },
    {
        code: "gerir_clientes",
        icon: "♧",
        label: "Gerir clientes",
        description: "Consultar e gerir a lista de clientes do laboratório.",
    },
    {
        code: "gerir_colaboradores",
        icon: "◇",
        label: "Gerir colaboradores",
        description: "Consultar, criar e atualizar contas de colaboradores.",
    },
    {
        code: "aceitar_utilizadores",
        icon: "✓",
        label: "Aceitar novos utilizadores",
        description: "Aprovar ou rejeitar pedidos de criação de conta.",
    },
    {
        code: "gerir_notificacoes",
        icon: "□",
        label: "Gerir notificações administrativas",
        description: "Aceder à área de notificações administrativas.",
    },
    {
        code: "gerir_administradores",
        icon: "♧",
        label: "Gerir administradores e permissões",
        description: "Consultar administradores e atribuir capacidades aos colaboradores.",
    },
    {
        code: "configurar_etapas",
        icon: "⚙",
        label: "Configurar etapas de produção",
        description: "Criar e configurar as etapas dos tipos de trabalho.",
    },
];

const capabilityCodes = new Set(CAPABILITIES.map(({ code }) => code));
const administratorRows = document.querySelector("#permission-admin-rows");
const administratorCount = document.querySelector("#permission-admin-count");
const collaboratorSelect = document.querySelector("#permission-collaborator");
const collaboratorCard = document.querySelector("#selected-collaborator");
const capabilityList = document.querySelector("#capability-list");
const selectionCount = document.querySelector("#capability-selection-count");
const statusMessage = document.querySelector("#permission-status");
const selectAllButton = document.querySelector("#select-all-capabilities");
const saveButton = document.querySelector("#save-permissions");
let collaborators = [];
let selectedCollaboratorId = null;
let originalCapabilities = new Set();
let currentUser = null;
let isSaving = false;

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

function renderAdministratorRows(administrators) {
    administratorRows.replaceChildren();

    if (administrators.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Ainda não existem administradores registados.", "table-placeholder");
        cell.colSpan = 5;
        row.append(cell);
        administratorRows.append(row);
        document.querySelector("#admin-total").textContent = "0";
        administratorCount.textContent = "Sem contas administrativas";
        return;
    }

    document.querySelector("#admin-total").textContent = String(administrators.length);
    administratorCount.textContent =
        `${administrators.length} ${administrators.length === 1 ? "conta com acesso administrativo" : "contas com acesso administrativo"}`;

    for (const administrator of administrators) {
        const row = document.createElement("tr");
        const nameCell = document.createElement("td");
        const name = document.createElement("strong");
        name.className = "access-admin-name";
        name.textContent = administrator.nome;
        const email = document.createElement("small");
        email.className = "access-admin-email";
        email.textContent = administrator.email;
        nameCell.append(name, email);

        const identifierCell = createCell(
            `ADM-${String(administrator.id).padStart(3, "0")}`,
            "access-admin-identifier",
        );
        const typeCell = createCell("Administrador");

        const statusCell = document.createElement("td");
        const status = document.createElement("span");
        status.className = `status-pill ${administrator.ativo ? "status-complete" : "status-inactive"}`;
        status.textContent = administrator.ativo ? "Ativo" : "Inativo";
        statusCell.append(status);

        const accessCell = document.createElement("td");
        accessCell.setAttribute("aria-label", "Acesso integral à plataforma");
        const accessIndicator = document.createElement("span");
        accessIndicator.className = "access-admin-lock";
        accessIndicator.setAttribute("aria-hidden", "true");
        const lockIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        lockIcon.setAttribute("viewBox", "0 0 24 24");
        lockIcon.setAttribute("fill", "none");
        lockIcon.setAttribute("focusable", "false");
        const lockBody = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        lockBody.setAttribute("x", "6");
        lockBody.setAttribute("y", "10");
        lockBody.setAttribute("width", "12");
        lockBody.setAttribute("height", "10");
        lockBody.setAttribute("rx", "2");
        const lockShackle = document.createElementNS("http://www.w3.org/2000/svg", "path");
        lockShackle.setAttribute("d", "M9 10V7a3 3 0 1 1 6 0v3");
        lockIcon.append(lockBody, lockShackle);
        accessIndicator.append(lockIcon);
        accessCell.append(accessIndicator);

        row.append(nameCell, identifierCell, typeCell, statusCell, accessCell);
        administratorRows.append(row);
    }
}

async function loadAdministrators() {
    try {
        let administrators = await apiRequest("/api/v1/admin/administradores/");
        if (administrators.length === 0 && currentUser.perfil === "administrador") {
            const profile = await apiRequest("/api/v1/admin/perfil/");
            administrators = [{
                id: currentUser.id,
                nome: profile.nome,
                email: profile.email,
                ativo: profile.ativo,
            }];
            renderAdministratorRows(administrators);
            administratorCount.textContent =
                "A apresentar o perfil atual; a lista completa não devolveu contas.";
            return;
        }
        renderAdministratorRows(administrators);
    } catch (error) {
        if (currentUser.perfil !== "administrador") {
            throw error;
        }

        try {
            const profile = await apiRequest("/api/v1/admin/perfil/");
            renderAdministratorRows([{
                id: currentUser.id,
                nome: profile.nome,
                email: profile.email,
                ativo: profile.ativo,
            }]);
            administratorCount.textContent =
                `A apresentar o perfil atual. A lista completa falhou: ${error.message}`;
        } catch (profileError) {
            administratorRows.replaceChildren();
            administratorCount.textContent =
                `Não foi possível carregar: ${profileError.message}`;
            throw profileError;
        }
    }
}

function selectedCollaborator() {
    return collaborators.find((collaborator) => collaborator.id === selectedCollaboratorId) || null;
}

function getVisibleSelection() {
    return new Set(
        [...capabilityList.querySelectorAll("input[name='capability']:checked")]
            .map((input) => input.value),
    );
}

function isDirty() {
    const current = getVisibleSelection();
    return current.size !== originalCapabilities.size
        || [...current].some((code) => !originalCapabilities.has(code));
}

function updateSelectionSummary() {
    const selected = getVisibleSelection();
    const collaborator = selectedCollaborator();
    selectionCount.replaceChildren();

    const icon = document.createElement("span");
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "✓";
    const label = document.createElement("span");
    label.textContent = collaborator
        ? `${selected.size} ${selected.size === 1 ? "capacidade administrativa selecionada" : "capacidades administrativas selecionadas"}`
        : "Selecione um colaborador.";
    selectionCount.append(icon, label);

    const allSelected = selected.size === CAPABILITIES.length;
    selectAllButton.textContent = allSelected ? "Desmarcar todas" : "Selecionar todas";
    selectAllButton.disabled = !collaborator || isSaving;
    saveButton.disabled = !collaborator || !isDirty() || isSaving;
}

function updateSummary() {
    document.querySelector("#active-collaborator-total").textContent =
        String(collaborators.filter((collaborator) => collaborator.ativo).length);
    document.querySelector("#delegated-permission-total").textContent =
        String(collaborators.reduce(
            (total, collaborator) => total + collaborator.permissoes.length,
            0,
        ));
}

function renderCapabilities() {
    const collaborator = selectedCollaborator();
    capabilityList.replaceChildren();
    collaboratorCard.hidden = !collaborator;
    selectAllButton.disabled = !collaborator || isSaving;
    saveButton.disabled = !collaborator || isSaving;

    if (!collaborator) {
        const empty = document.createElement("p");
        empty.className = "table-placeholder capability-empty";
        empty.textContent = "Selecione um colaborador para carregar as capacidades.";
        capabilityList.append(empty);
        updateSelectionSummary();
        return;
    }

    const nameParts = collaborator.nome.trim().split(/\s+/);
    document.querySelector("#selected-collaborator-avatar").textContent =
        nameParts.slice(0, 2).map((part) => part[0]).join("").toLocaleUpperCase("pt-PT");
    document.querySelector("#selected-collaborator-name").textContent = collaborator.nome;
    document.querySelector("#selected-collaborator-contact").textContent = [
        collaborator.email,
        collaborator.funcao_especialidade,
        collaborator.telefone,
    ].filter(Boolean).join(" · ");

    const permissions = Array.isArray(collaborator.permissoes)
        ? collaborator.permissoes
        : [];
    originalCapabilities = new Set(permissions.filter((code) => capabilityCodes.has(code)));

    for (const capability of CAPABILITIES) {
        const label = document.createElement("label");
        label.className = "capability-card";
        const icon = document.createElement("span");
        icon.className = "capability-card-icon";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = capability.icon;

        const details = document.createElement("span");
        details.className = "capability-card-details";
        const title = document.createElement("strong");
        title.textContent = capability.label;
        const description = document.createElement("small");
        description.textContent = capability.description;
        details.append(title, description);

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.name = "capability";
        checkbox.value = capability.code;
        checkbox.checked = originalCapabilities.has(capability.code);
        checkbox.disabled = isSaving
            || (!collaborator.ativo && !checkbox.checked);
        checkbox.addEventListener("change", updateSelectionSummary);

        label.append(icon, details, checkbox);
        capabilityList.append(label);
    }

    updateSelectionSummary();
}

function renderCollaboratorOptions() {
    collaboratorSelect.replaceChildren();
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = collaborators.length
        ? "Selecione um colaborador"
        : "Não existem colaboradores registados";
    collaboratorSelect.append(placeholder);

    for (const collaborator of collaborators) {
        const option = document.createElement("option");
        option.value = String(collaborator.id);
        option.textContent = `${collaborator.nome} · ${collaborator.funcao_especialidade || "Colaborador"}${collaborator.ativo ? "" : " · Inativo"}`;
        collaboratorSelect.append(option);
    }
    collaboratorSelect.disabled = collaborators.length === 0;
}

async function loadPermissions() {
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A carregar permissões…";
    saveButton.disabled = true;
    selectAllButton.disabled = true;
    collaboratorSelect.disabled = true;

    try {
        currentUser = await apiRequest("/api/v1/auth/me/");
        if (!hasCapability(currentUser, "gerir_administradores")) {
            clearSession();
            window.location.replace("/");
            return;
        }

        configureStaffArea(currentUser);
        document.querySelector("#sidebar-email").textContent = currentUser.email;
        document.querySelector("#sidebar-name").textContent = currentUser.nome;
        const adminRequest = loadAdministrators();
        const collaboratorRequest = apiRequest("/api/v1/colaboradores/");
        const [adminResult, collaboratorResult] = await Promise.allSettled([
            adminRequest,
            collaboratorRequest,
        ]);

        if (collaboratorResult.status === "rejected") {
            throw collaboratorResult.reason;
        }

        collaborators = collaboratorResult.value;
        renderCollaboratorOptions();
        updateSummary();
        if (collaborators.length) {
            selectedCollaboratorId = collaborators[0].id;
            collaboratorSelect.value = String(selectedCollaboratorId);
        }
        renderCapabilities();

        if (adminResult.status === "rejected") {
            statusMessage.textContent =
                `As permissões dos colaboradores foram carregadas, mas a lista de administradores falhou: ${adminResult.reason.message}`;
            statusMessage.classList.add("dashboard-status-error");
            return;
        }
        statusMessage.textContent = collaborators.length
            ? "Selecione uma capacidade e guarde para aplicar as alterações."
            : "Ainda não existem colaboradores para receber capacidades.";
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível carregar as permissões.";
        statusMessage.classList.add("dashboard-status-error");
        administratorRows.replaceChildren();
        administratorCount.textContent = "Não foi possível carregar os administradores.";
        collaboratorSelect.replaceChildren();
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "Não foi possível carregar os colaboradores";
        collaboratorSelect.append(option);
        capabilityList.replaceChildren();
        renderCapabilities();
    }
}

collaboratorSelect.addEventListener("change", () => {
    const previousId = selectedCollaboratorId;
    const nextId = Number(collaboratorSelect.value);
    if (isDirty() && !window.confirm("Descartar as alterações ainda não guardadas?")) {
        collaboratorSelect.value = previousId === null ? "" : String(previousId);
        return;
    }
    selectedCollaboratorId = Number.isSafeInteger(nextId) && nextId > 0 ? nextId : null;
    renderCapabilities();
});

selectAllButton.addEventListener("click", () => {
    const selectAll = getVisibleSelection().size !== CAPABILITIES.length;
    capabilityList.querySelectorAll("input[name='capability']").forEach((checkbox) => {
        if (!checkbox.disabled) {
            checkbox.checked = selectAll;
        }
    });
    updateSelectionSummary();
});

saveButton.addEventListener("click", async () => {
    const collaborator = selectedCollaborator();
    if (!collaborator || !isDirty() || isSaving) {
        return;
    }

    isSaving = true;
    saveButton.disabled = true;
    selectAllButton.disabled = true;
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A guardar capacidades na base de dados…";

    const visibleSelection = getVisibleSelection();
    const existingUnmanagedCodes = collaborator.permissoes.filter(
        (code) => !capabilityCodes.has(code),
    );
    const permissions = [...new Set([...existingUnmanagedCodes, ...visibleSelection])];

    try {
        const updated = await apiRequest(
            `/api/v1/colaboradores/${encodeURIComponent(collaborator.id)}/`,
            {
                method: "PATCH",
                body: { permissoes: permissions },
            },
        );
        collaborator.permissoes = updated.permissoes;
        updateSummary();
        renderCapabilities();
        statusMessage.textContent = `Permissões de ${collaborator.nome} guardadas com sucesso.`;
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível guardar as permissões.";
        statusMessage.classList.add("dashboard-status-error");
    } finally {
        isSaving = false;
        renderCapabilities();
    }
});

loadPermissions();
