import { apiRequest, clearSession } from "./api.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const svgNamespace = "http://www.w3.org/2000/svg";
const workTypeList = document.querySelector("#work-type-list");
const workTypeCount = document.querySelector("#work-type-count");
const createForm = document.querySelector("#stage-create-form");
const newStageName = document.querySelector("#new-stage-name");
const addStageButton = document.querySelector("#add-stage-button");
const addStageToggle = document.querySelector("#show-create-stage");
const stageRows = document.querySelector("#stage-rows");
const statusMessage = document.querySelector("#stage-status");
const refreshButton = document.querySelector("#refresh-stages");
const selectedTypeName = document.querySelector("#selected-type-name");
const stageCount = document.querySelector("#stage-count");
const requestTimeoutMs = 15000;
const iconPaths = {
    layers: "m12 3 9 4.5-9 4.5-9-4.5L12 3Zm-9 9 9 4.5 9-4.5m-18 4.5 9 4.5 9-4.5",
    chevron: "m9 18 6-6-6-6",
    up: "m18 15-6-6-6 6",
    down: "m6 9 6 6 6-6",
    check: "m5 12 4 4L19 6",
    sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-5v2m0 14v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M3 12h2m14 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42",
};
let workTypes = [];
let stages = [];
let selectedWorkTypeId = null;
const stagesByType = new Map();

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

function setStatus(message, isError = false) {
    statusMessage.textContent = message;
    statusMessage.classList.toggle("dashboard-status-error", isError);
}

function createIcon(name, className = "stage-icon") {
    const icon = document.createElementNS(svgNamespace, "svg");
    icon.setAttribute("class", className);
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("aria-hidden", "true");
    icon.setAttribute("fill", "none");
    icon.setAttribute("stroke", "currentColor");
    icon.setAttribute("stroke-width", "1.8");
    icon.setAttribute("stroke-linecap", "round");
    icon.setAttribute("stroke-linejoin", "round");

    const path = document.createElementNS(svgNamespace, "path");
    path.setAttribute("d", iconPaths[name]);
    icon.append(path);
    return icon;
}

async function requestWithTimeout(path, options = {}) {
    const controller = new AbortController();
    let timeoutId;
    const request = apiRequest(path, { ...options, signal: controller.signal });
    const timeout = new Promise((resolve, reject) => {
        timeoutId = window.setTimeout(() => {
            reject(new Error("O servidor demorou demasiado tempo a responder. Tenta novamente."));
            controller.abort();
        }, requestTimeoutMs);
    });
    try {
        return await Promise.race([request, timeout]);
    } catch (error) {
        if (error?.name === "AbortError") {
            throw new Error("O servidor demorou demasiado tempo a responder. Tenta novamente.");
        }
        throw error;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

function renderWorkTypes() {
    workTypeList.replaceChildren();
    workTypeCount.textContent =
        `${workTypes.length} ${workTypes.length === 1 ? "fluxo configurado" : "fluxos configurados"}`;

    for (const workType of workTypes) {
        const typeId = Number(workType.id);
        const typeStages = stagesByType.get(typeId);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "stage-type-option";
        button.dataset.workTypeId = String(typeId);
        button.setAttribute("aria-pressed", String(typeId === selectedWorkTypeId));
        if (typeId === selectedWorkTypeId) {
            button.classList.add("is-selected");
        }

        const details = document.createElement("span");
        details.className = "stage-type-details";
        const name = document.createElement("span");
        name.className = "stage-type-name";
        name.textContent = workType.ativo ? workType.nome : `${workType.nome} (inativo)`;
        const count = document.createElement("span");
        count.className = "stage-type-stage-count";
        count.textContent = typeStages
            ? `${typeStages.length} ${typeStages.length === 1 ? "etapa" : "etapas"}`
            : "Seleciona para ver etapas";
        details.append(name, count);

        const arrow = document.createElement("span");
        arrow.className = "stage-type-arrow";
        arrow.setAttribute("aria-hidden", "true");
        arrow.append(createIcon("chevron", "stage-icon"));
        button.append(createIcon("layers", "stage-type-icon"), details, arrow);
        workTypeList.append(button);
    }

    const selectedType = workTypes.find((type) => Number(type.id) === selectedWorkTypeId);
    selectedTypeName.textContent = selectedType?.nome || "Sem tipos de trabalho";
    addStageToggle.disabled = !selectedType;
}

function renderStages() {
    const orderedStages = [...stages].sort(
        (left, right) => left.ordem - right.ordem || left.id - right.id,
    );
    stageCount.textContent =
        `${orderedStages.length} ${orderedStages.length === 1 ? "etapa" : "etapas"}`;
    stageRows.replaceChildren();

    if (orderedStages.length === 0) {
        const emptyState = document.createElement("p");
        emptyState.className = "stage-empty-state";
        emptyState.textContent = workTypes.length === 0
            ? "Não existem tipos de trabalho configurados."
            : "Este tipo de trabalho ainda não tem etapas.";
        stageRows.append(emptyState);
        return;
    }

    orderedStages.forEach((stage, index) => {
        const row = document.createElement("article");
        row.className = "stage-card";
        row.setAttribute("role", "listitem");

        const number = document.createElement("span");
        number.className = "stage-step-number";
        number.textContent = String(index + 1).padStart(2, "0");
        number.setAttribute("aria-hidden", "true");

        const main = document.createElement("div");
        main.className = "stage-card-main";
        const nameInput = document.createElement("input");
        nameInput.className = "stage-name-input";
        nameInput.type = "text";
        nameInput.maxLength = 150;
        nameInput.value = stage.nome_etapa;
        nameInput.dataset.stageName = String(stage.id);
        nameInput.setAttribute("aria-label", `Nome da etapa ${index + 1}`);
        const description = document.createElement("span");
        description.className = "stage-card-description";
        description.textContent = "Etapa do fluxo de produção";
        main.append(nameInput, description);

        const state = document.createElement("span");
        state.className = `stage-state ${stage.ativa ? "is-active" : "is-inactive"}`;
        state.textContent = stage.ativa ? "Ativa" : "Inativa";
        state.setAttribute("aria-label", `Estado da etapa: ${state.textContent.toLowerCase()}`);

        const actions = document.createElement("div");
        actions.className = "stage-action-group";

        const moveUpButton = document.createElement("button");
        moveUpButton.type = "button";
        moveUpButton.className = "permission-action stage-order-button";
        moveUpButton.dataset.stageId = String(stage.id);
        moveUpButton.dataset.action = "move-up";
        moveUpButton.dataset.boundary = String(index === 0);
        moveUpButton.disabled = index === 0;
        moveUpButton.setAttribute("aria-label", `Mover ${stage.nome_etapa} para cima`);
        moveUpButton.title = `Mover ${stage.nome_etapa} para cima`;
        moveUpButton.append(createIcon("up"));

        const moveDownButton = document.createElement("button");
        moveDownButton.type = "button";
        moveDownButton.className = "permission-action stage-order-button";
        moveDownButton.dataset.stageId = String(stage.id);
        moveDownButton.dataset.action = "move-down";
        moveDownButton.dataset.boundary = String(index === orderedStages.length - 1);
        moveDownButton.disabled = index === orderedStages.length - 1;
        moveDownButton.setAttribute("aria-label", `Mover ${stage.nome_etapa} para baixo`);
        moveDownButton.title = `Mover ${stage.nome_etapa} para baixo`;
        moveDownButton.append(createIcon("down"));

        const saveButton = document.createElement("button");
        saveButton.type = "button";
        saveButton.className = "permission-action stage-save-button";
        saveButton.dataset.stageId = String(stage.id);
        saveButton.dataset.action = "save";
        saveButton.setAttribute("aria-label", `Guardar nome da etapa ${stage.nome_etapa}`);
        saveButton.title = "Guardar nome";
        saveButton.disabled = true;
        saveButton.append(createIcon("check"));

        const toggleButton = document.createElement("button");
        toggleButton.type = "button";
        toggleButton.className = `permission-action stage-toggle-button${stage.ativa ? " granted" : ""}`;
        toggleButton.dataset.stageId = String(stage.id);
        toggleButton.dataset.action = "toggle";
        toggleButton.setAttribute(
            "aria-label",
            `${stage.ativa ? "Desativar" : "Ativar"} etapa ${stage.nome_etapa}`,
        );
        toggleButton.title = stage.ativa ? "Desativar etapa" : "Ativar etapa";
        toggleButton.setAttribute("aria-pressed", String(stage.ativa));
        toggleButton.append(createIcon("sun"));

        actions.append(moveUpButton, moveDownButton, saveButton, toggleButton);
        row.append(number, main, state, actions);
        stageRows.append(row);
    });
}

async function loadStages(typeId, successMessage = "") {
    if (!typeId) {
        stages = [];
        renderStages();
        return;
    }

    setStatus("A carregar etapas…");
    try {
        const loadedStages = await requestWithTimeout(`/api/v1/tipos-trabalho/${typeId}/etapas/`);
        stagesByType.set(Number(typeId), loadedStages);
        renderWorkTypes();
        if (Number(typeId) === selectedWorkTypeId) {
            stages = loadedStages;
            renderStages();
            setStatus(successMessage || `${stages.length} ${stages.length === 1 ? "etapa carregada." : "etapas carregadas."}`);
        }
    } catch (error) {
        if (Number(typeId) === selectedWorkTypeId) {
            stages = [];
            renderStages();
            setStatus(error.message || "Não foi possível carregar as etapas.", true);
        }
    }
}

async function loadConfiguration() {
    refreshButton.disabled = true;
    addStageToggle.disabled = true;
    workTypes = [];
    stages = [];
    selectedWorkTypeId = null;
    stagesByType.clear();
    workTypeList.replaceChildren();
    stageRows.replaceChildren();
    workTypeCount.textContent = "A carregar fluxos…";
    selectedTypeName.textContent = "A carregar…";
    stageCount.textContent = "— etapas";
    setStatus("A carregar configuração…");

    try {
        const [user, result] = await Promise.all([
            requestWithTimeout("/api/v1/auth/me/"),
            requestWithTimeout("/api/v1/tipos-trabalho/"),
        ]);
        if (!hasCapability(user, "configurar_etapas")) {
            clearSession();
            window.location.replace("/");
            return;
        }

        configureStaffArea(user);
        document.querySelector("#sidebar-email").textContent = user.email;
        workTypes = result;
        if (workTypes.length === 0) {
            selectedTypeName.textContent = "Sem tipos de trabalho";
            renderWorkTypes();
            renderStages();
            setStatus("Ainda não existem tipos de trabalho configurados.");
            return;
        }

        selectedWorkTypeId = Number(workTypes[0].id);
        renderWorkTypes();
        stageCount.textContent = "A carregar…";
        const loadingMessage = document.createElement("p");
        loadingMessage.className = "stage-empty-state";
        loadingMessage.textContent = "A carregar etapas…";
        stageRows.replaceChildren(loadingMessage);
        await loadStages(selectedWorkTypeId);
    } catch (error) {
        setStatus(error.message || "Não foi possível carregar a configuração.", true);
        workTypeList.replaceChildren();
        stageRows.replaceChildren();
        workTypeCount.textContent = "— fluxos";
        selectedTypeName.textContent = "Não foi possível carregar";
        stageCount.textContent = "— etapas";
    } finally {
        refreshButton.disabled = false;
        addStageToggle.disabled = !Number.isSafeInteger(selectedWorkTypeId);
    }
}

addStageToggle.addEventListener("click", () => {
    createForm.hidden = !createForm.hidden;
    addStageToggle.setAttribute("aria-expanded", String(!createForm.hidden));
    if (!createForm.hidden) {
        newStageName.focus();
    }
});

createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = newStageName.value.trim();
    if (!Number.isSafeInteger(selectedWorkTypeId) || !name) {
        setStatus("Indica o nome da etapa.", true);
        return;
    }
    const typeId = selectedWorkTypeId;

    addStageButton.disabled = true;
    setStatus("A adicionar etapa…");
    try {
        await apiRequest(`/api/v1/tipos-trabalho/${typeId}/etapas/`, {
            method: "POST",
            body: { nome_etapa: name },
        });
        newStageName.value = "";
        createForm.hidden = true;
        addStageToggle.setAttribute("aria-expanded", "false");
        await loadStages(typeId, "Etapa adicionada aos trabalhos em curso e ao modelo.");
    } catch (error) {
        setStatus(error.message || "Não foi possível adicionar a etapa.", true);
    } finally {
        addStageButton.disabled = false;
    }
});

workTypeList.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) {
        return;
    }
    const button = event.target.closest("button[data-work-type-id]");
    if (!button) {
        return;
    }
    selectedWorkTypeId = Number(button.dataset.workTypeId);
    stages = stagesByType.get(selectedWorkTypeId) || [];
    renderWorkTypes();
    if (stagesByType.has(selectedWorkTypeId)) {
        renderStages();
    } else {
        stageCount.textContent = "A carregar…";
        const loadingMessage = document.createElement("p");
        loadingMessage.className = "stage-empty-state";
        loadingMessage.textContent = "A carregar etapas…";
        stageRows.replaceChildren(loadingMessage);
    }
    void loadStages(selectedWorkTypeId);
});

stageRows.addEventListener("input", (event) => {
    if (!(event.target instanceof HTMLInputElement) || !event.target.matches("[data-stage-name]")) {
        return;
    }
    const row = event.target.closest(".stage-card");
    const stage = stages.find((item) => String(item.id) === event.target.dataset.stageName);
    const saveButton = row.querySelector('button[data-action="save"]');
    const hasUnsavedName = stage && event.target.value.trim() !== stage.nome_etapa;
    saveButton.disabled = !hasUnsavedName;
    for (const button of row.querySelectorAll('button[data-action]:not([data-action="save"])')) {
        button.disabled = Boolean(hasUnsavedName) || button.dataset.boundary === "true";
    }
});

stageRows.addEventListener("click", async (event) => {
    if (!(event.target instanceof Element)) {
        return;
    }
    const button = event.target.closest("button[data-stage-id][data-action]");
    if (!button) {
        return;
    }

    const stageId = Number(button.dataset.stageId);
    const action = button.dataset.action;
    const stage = stages.find((item) => item.id === stageId);
    if (!Number.isSafeInteger(stageId) || !stage) {
        setStatus("Não foi possível identificar a etapa selecionada.", true);
        return;
    }

    let update = {};
    let successMessage = "Etapa atualizada.";
    if (action === "save") {
        const nameInput = stageRows.querySelector(`[data-stage-name="${stageId}"]`);
        const name = nameInput.value.trim();
        if (!name) {
            setStatus("O nome da etapa não pode ficar vazio.", true);
            nameInput.focus();
            return;
        }
        update = { nome_etapa: name };
        successMessage = "Nome da etapa atualizado.";
    } else if (action === "toggle") {
        if (stage.ativa
            && !window.confirm(
                `Desativar "${stage.nome_etapa}" nos trabalhos em curso? Os concluídos não serão alterados.`,
            )) {
            return;
        }
        update = { ativa: !stage.ativa };
        successMessage = stage.ativa ? "Etapa desativada." : "Etapa ativada.";
    } else if (action === "move-up" || action === "move-down") {
        const orderedStages = [...stages].sort(
            (left, right) => left.ordem - right.ordem || left.id - right.id,
        );
        const index = orderedStages.findIndex((item) => item.id === stageId);
        const neighbor = orderedStages[index + (action === "move-up" ? -1 : 1)];
        if (!neighbor) {
            return;
        }
        update = { ordem: neighbor.ordem };
        successMessage = "Ordem das etapas atualizada.";
    } else {
        return;
    }

    const row = button.closest(".stage-card");
    for (const rowButton of row.querySelectorAll("button")) {
        rowButton.disabled = true;
    }
    setStatus("A atualizar etapa…");
    try {
        await apiRequest(`/api/v1/etapas-template/${stageId}/`, {
            method: "PATCH",
            body: update,
        });
        await loadStages(selectedWorkTypeId, successMessage);
    } catch (error) {
        setStatus(error.message || "Não foi possível atualizar a etapa.", true);
        const nameInput = row.querySelector("[data-stage-name]");
        const hasUnsavedName = nameInput.value.trim() !== stage.nome_etapa;
        for (const rowButton of row.querySelectorAll("button[data-action]")) {
            if (rowButton.dataset.action === "save") {
                rowButton.disabled = !hasUnsavedName;
            } else {
                rowButton.disabled = Boolean(hasUnsavedName)
                    || rowButton.dataset.boundary === "true";
            }
        }
    }
});

refreshButton.addEventListener("click", loadConfiguration);

loadConfiguration();
