import { apiRequest, clearSession } from "./api.js";
import { createCell } from "./admin-ui.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const collaboratorRows = document.querySelector("#collaborator-rows");
const searchInput = document.querySelector("#collaborator-search");
const statusFilter = document.querySelector("#collaborator-status-filter");
const statusMessage = document.querySelector("#collaborator-status");
const editModalElement = document.querySelector("#collaborator-edit-modal");
const editModal = bootstrap.Modal.getOrCreateInstance(editModalElement);
const editForm = document.querySelector("#collaborator-edit-form");
const editNameInput = document.querySelector("#collaborator-edit-name");
const editEmailInput = document.querySelector("#collaborator-edit-email");
const editPhoneInput = document.querySelector("#collaborator-edit-phone");
const editFunctionInput = document.querySelector("#collaborator-edit-function");
const editActiveInput = document.querySelector("#collaborator-edit-active");
const editReceptionInput = document.querySelector("#collaborator-edit-reception");
const editStatusMessage = document.querySelector("#collaborator-edit-status");
const saveCollaboratorButton = document.querySelector("#save-collaborator-button");
const createModalElement = document.querySelector("#collaborator-create-modal");
const createModal = bootstrap.Modal.getOrCreateInstance(createModalElement);
const createForm = document.querySelector("#collaborator-create-form");
const createFields = document.querySelector("#collaborator-create-fields");
const createStatusMessage = document.querySelector("#collaborator-create-status");
const createInviteSuccess = document.querySelector("#collaborator-invite-success");
const createInviteLink = document.querySelector("#collaborator-invite-link");
const createInviteStatus = document.querySelector("#collaborator-invite-status");
const createActions = document.querySelector("#collaborator-create-actions");
const inviteActions = document.querySelector("#collaborator-invite-actions");
const saveNewCollaboratorButton = document.querySelector("#save-new-collaborator-button");
let collaborators = [];

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

function renderCollaborators() {
    const searchTerm = searchInput.value.trim().toLocaleLowerCase("pt-PT");
    const selectedStatus = statusFilter.value;
    const filteredCollaborators = collaborators.filter((collaborator) => {
        const searchableText = [
            collaborator.id,
            collaborator.nome,
            collaborator.email,
            collaborator.telefone,
            collaborator.funcao_especialidade,
        ].filter(Boolean).join(" ").toLocaleLowerCase("pt-PT");
        const matchesStatus = !selectedStatus
            || (selectedStatus === "active" && collaborator.ativo)
            || (selectedStatus === "inactive" && !collaborator.ativo);

        return (!searchTerm || searchableText.includes(searchTerm)) && matchesStatus;
    });

    document.querySelector("#collaborator-count").textContent =
        `${filteredCollaborators.length} de ${collaborators.length} ${collaborators.length === 1 ? "colaborador" : "colaboradores"}`;
    statusMessage.textContent = searchTerm || selectedStatus
        ? `${filteredCollaborators.length} resultados encontrados.`
        : `${collaborators.length} ${collaborators.length === 1 ? "colaborador carregado." : "colaboradores carregados."}`;
    collaboratorRows.replaceChildren();

    if (filteredCollaborators.length === 0) {
        const row = document.createElement("tr");
        const message = collaborators.length === 0
            ? "Ainda não existem colaboradores registados."
            : "Nenhum colaborador corresponde aos filtros selecionados.";
        const cell = createCell(message, "table-placeholder");
        cell.colSpan = 4;
        row.append(cell);
        collaboratorRows.append(row);
        return;
    }

    for (const collaborator of filteredCollaborators) {
        const row = document.createElement("tr");
        row.append(createCell(collaborator.nome), createCell(collaborator.email));

        const statusCell = document.createElement("td");
        const statusBadge = document.createElement("span");
        statusBadge.className = `status-pill ${collaborator.ativo ? "status-complete" : "status-inactive"}`;
        statusBadge.textContent = collaborator.ativo ? "Ativo" : "Inativo";
        statusCell.append(statusBadge);

        const actionCell = document.createElement("td");
        const editButton = document.createElement("button");
        editButton.className = "permission-action";
        editButton.type = "button";
        editButton.dataset.collaboratorEditId = String(collaborator.id);
        editButton.textContent = "Editar";
        editButton.setAttribute("aria-haspopup", "dialog");
        editButton.setAttribute("aria-label", `Editar colaborador ${collaborator.nome}`);
        actionCell.append(editButton);

        row.append(statusCell, actionCell);
        collaboratorRows.append(row);
    }
}

function showStatus(element, message, isError = false) {
    element.textContent = message;
    element.hidden = !message;
    element.classList.toggle("dashboard-status-error", isError);
}

function showEditStatus(message, isError = false) {
    showStatus(editStatusMessage, message, isError);
}

function openEditModal(collaborator) {
    editForm.dataset.collaboratorId = String(collaborator.id);
    editNameInput.value = collaborator.nome || "";
    editEmailInput.value = collaborator.email || "";
    editPhoneInput.value = collaborator.telefone || "";
    editFunctionInput.value = collaborator.funcao_especialidade || "";
    editActiveInput.value = collaborator.ativo ? "true" : "false";
    editReceptionInput.checked = collaborator.permissoes.includes("rececao_trabalhos");
    saveCollaboratorButton.disabled = false;
    showEditStatus("");
    editModal.show();
}

async function loadCollaborators() {
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A carregar colaboradores…";

    try {
        const [user, result] = await Promise.all([
            apiRequest("/api/v1/auth/me/"),
            apiRequest("/api/v1/colaboradores/"),
        ]);
        if (!hasCapability(user, "gerir_colaboradores")) {
            clearSession();
            window.location.replace("/");
            return;
        }

        configureStaffArea(user);
        document.querySelector("#sidebar-email").textContent = user.email;
        collaborators = result;
        renderCollaborators();
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível carregar os colaboradores.";
        statusMessage.classList.add("dashboard-status-error");
        collaboratorRows.replaceChildren();
    }
}

collaboratorRows.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) {
        return;
    }

    const editButton = event.target.closest("[data-collaborator-edit-id]");
    if (!editButton) {
        return;
    }

    const collaborator = collaborators.find(
        (item) => String(item.id) === editButton.dataset.collaboratorEditId,
    );
    if (!collaborator) {
        statusMessage.textContent = "O colaborador selecionado já não está na lista.";
        statusMessage.classList.add("dashboard-status-error");
        return;
    }

    openEditModal(collaborator);
});

editForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!editForm.reportValidity()) {
        return;
    }

    saveCollaboratorButton.disabled = true;
    showEditStatus("A guardar alterações…");

    try {
        const collaboratorId = editForm.dataset.collaboratorId;
        const updatedCollaborator = await apiRequest(
            `/api/v1/colaboradores/${encodeURIComponent(collaboratorId)}/`,
            {
                method: "PATCH",
                body: {
                    nome: editNameInput.value.trim(),
                    email: editEmailInput.value.trim(),
                    telefone: editPhoneInput.value.trim(),
                    funcao_especialidade: editFunctionInput.value.trim(),
                    ativo: editActiveInput.value === "true",
                    permissoes: editReceptionInput.checked
                        ? ["rececao_trabalhos"]
                        : [],
                },
            },
        );
        collaborators = collaborators.map((collaborator) => (
            String(collaborator.id) === String(updatedCollaborator.id)
                ? { ...collaborator, ...updatedCollaborator }
                : collaborator
        ));
        renderCollaborators();
        statusMessage.textContent = "Colaborador atualizado com sucesso.";
        statusMessage.classList.remove("dashboard-status-error");
        editModal.hide();
    } catch (error) {
        showEditStatus(error.message || "Não foi possível guardar o colaborador.", true);
    } finally {
        saveCollaboratorButton.disabled = false;
    }
});

createModalElement.addEventListener("show.bs.modal", () => {
    createForm.reset();
    createFields.hidden = false;
    createInviteSuccess.hidden = true;
    createActions.hidden = false;
    inviteActions.hidden = true;
    createInviteLink.value = "";
    saveNewCollaboratorButton.disabled = false;
    showStatus(createStatusMessage, "");
    showStatus(createInviteStatus, "");
});

createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!createForm.reportValidity()) {
        return;
    }

    saveNewCollaboratorButton.disabled = true;
    showStatus(createStatusMessage, "A criar colaborador e convite…");

    try {
        const newCollaborator = await apiRequest("/api/v1/colaboradores/", {
            method: "POST",
            body: {
                nome: document.querySelector("#collaborator-create-name").value.trim(),
                email: document.querySelector("#collaborator-create-email").value.trim(),
                telefone: document.querySelector("#collaborator-create-phone").value.trim(),
                funcao_especialidade: document
                    .querySelector("#collaborator-create-function").value.trim(),
                ativo: document.querySelector("#collaborator-create-active").value === "true",
                permissoes: document.querySelector("#collaborator-create-reception").checked
                    ? ["rececao_trabalhos"]
                    : [],
            },
        });
        if (!newCollaborator.link_convite) {
            throw new Error("O colaborador foi criado, mas o servidor não devolveu o convite.");
        }

        collaborators = [...collaborators, newCollaborator].sort((first, second) =>
            first.nome.localeCompare(second.nome, "pt-PT"));
        renderCollaborators();
        statusMessage.textContent = "Colaborador criado com sucesso.";
        statusMessage.classList.remove("dashboard-status-error");
        createInviteLink.value = newCollaborator.link_convite;
        createFields.hidden = true;
        createInviteSuccess.hidden = false;
        createActions.hidden = true;
        inviteActions.hidden = false;
    } catch (error) {
        showStatus(
            createStatusMessage,
            error.message || "Não foi possível criar o colaborador.",
            true,
        );
        saveNewCollaboratorButton.disabled = false;
    }
});

document.querySelector("#copy-collaborator-invite").addEventListener("click", async () => {
    try {
        if (!navigator.clipboard?.writeText) {
            throw new Error("A cópia automática não está disponível neste navegador.");
        }
        await navigator.clipboard.writeText(createInviteLink.value);
        showStatus(createInviteStatus, "Link copiado.");
    } catch (error) {
        createInviteLink.focus();
        createInviteLink.select();
        showStatus(
            createInviteStatus,
            error.message || "Selecione e copie o link manualmente.",
            true,
        );
    }
});

editModalElement.addEventListener("hidden.bs.modal", () => {
    editForm.reset();
    delete editForm.dataset.collaboratorId;
    showEditStatus("");
});

createModalElement.addEventListener("hidden.bs.modal", () => {
    createForm.reset();
    createFields.hidden = false;
    createInviteSuccess.hidden = true;
    createActions.hidden = false;
    inviteActions.hidden = true;
    createInviteLink.value = "";
    saveNewCollaboratorButton.disabled = false;
    showStatus(createStatusMessage, "");
    showStatus(createInviteStatus, "");
});

searchInput.addEventListener("input", renderCollaborators);
statusFilter.addEventListener("change", renderCollaborators);

loadCollaborators();
