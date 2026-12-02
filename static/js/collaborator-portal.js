import { apiRequest, clearSession } from "./api.js";
import { formatDate, statusTone } from "./admin-ui.js";

const notice = document.querySelector("#staff-notice");
const activeList = document.querySelector("#staff-work-list");
const completedList = document.querySelector("#staff-completed-list");
const notesWorkList = document.querySelector("#staff-notes-work-list");
const activeDetail = document.querySelector("#staff-work-detail");
const completedDetail = document.querySelector("#staff-completed-detail");
const notesDetail = document.querySelector("#staff-team-notes");
const viewButtons = [...document.querySelectorAll("[data-staff-view-button]")];
const views = [...document.querySelectorAll("[data-staff-view]")];

let currentUser;
let activeWorks = [];
let completedWorks = [];
let selectedWorkId = null;
let selectedCompletedId = null;
let selectedNotesWorkId = null;

document.querySelector("#staff-logout").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

document.querySelector("#staff-refresh").addEventListener("click", loadPortal);

viewButtons.forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.staffViewButton));
});

function showView(name) {
    viewButtons.forEach((button) => {
        const selected = button.dataset.staffViewButton === name;
        button.classList.toggle("active", selected);
        button.setAttribute("aria-current", selected ? "page" : "false");
    });
    views.forEach((view) => {
        view.hidden = view.dataset.staffView !== name;
    });
    const titles = {
        available: "Execução e etapas",
        completed: "Trabalhos realizados",
        notes: "Notas da equipa",
    };
    document.querySelector("#staff-page-title").textContent = titles[name];
    setNotice("");
}

function setNotice(message, isError = false) {
    notice.textContent = message;
    notice.classList.toggle("portal-notice-error", isError);
}

function setText(element, value, fallback = "—") {
    element.textContent = value || fallback;
}

function makeElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) {
        element.className = className;
    }
    if (text !== undefined) {
        element.textContent = text;
    }
    return element;
}

function initials(name, fallback) {
    const words = (name || fallback || "").trim().split(/\s+/).filter(Boolean);
    return words.slice(0, 2).map((word) => word[0]).join("").toLocaleUpperCase("pt-PT") || "CO";
}

function updateUser(user) {
    const name = user.nome || "Colaborador";
    const avatar = initials(name, user.email);
    setText(document.querySelector("#staff-user-name"), name);
    setText(document.querySelector("#staff-user-email"), user.email);
    setText(document.querySelector("#staff-banner-name"), name);
    document.querySelector("#staff-avatar").textContent = avatar;
    document.querySelector("#staff-avatar-banner").textContent = avatar;
}

function getArray(data) {
    if (Array.isArray(data)) {
        return data;
    }
    return Array.isArray(data?.results) ? data.results : [];
}

function renderWorkList(container, works, selectedId, onSelect, emptyText) {
    container.replaceChildren();
    if (works.length === 0) {
        container.append(makeElement("p", "portal-empty-state", emptyText));
        return;
    }
    for (const work of works) {
        const button = makeElement("button", "staff-work-list-item");
        button.type = "button";
        button.classList.toggle("selected", work.id === selectedId);
        button.setAttribute("aria-pressed", String(work.id === selectedId));
        const copy = makeElement("span", "staff-work-list-copy");
        const title = makeElement("strong", "", work.tipo_trabalho_nome || work.natureza || "Trabalho");
        const patient = makeElement("span", "", work.paciente_nome || "Paciente por identificar");
        const metadata = makeElement(
            "small",
            "",
            `#TR ${work.id} · ${work.cliente_nome || "Clínica não indicada"}`,
        );
        copy.append(title, patient, metadata);
        const badge = makeElement("span", `status-pill ${statusTone(work.estado)}`, work.estado || "Sem estado");
        const arrow = makeElement("span", "staff-work-arrow", "›");
        arrow.setAttribute("aria-hidden", "true");
        button.append(copy, badge, arrow);
        button.addEventListener("click", () => onSelect(work));
        container.append(button);
    }
}

function addSection(parent, title, content) {
    const section = makeElement("section", "staff-detail-section");
    section.append(makeElement("h3", "", title), content);
    parent.append(section);
    return section;
}

function renderKeyValue(label, value) {
    const item = makeElement("div", "staff-detail-field");
    item.append(makeElement("small", "", label), makeElement("strong", "", value || "—"));
    return item;
}

function renderStage(stage, workId, canAct) {
    const item = makeElement("article", "staff-stage-item");
    const heading = makeElement("div", "staff-stage-heading");
    const title = makeElement("strong", "", stage.nome);
    const stateLabel = {
        pendente: "Por fazer",
        "Por Iniciar": "Por fazer",
        em_progresso: "Em processamento",
        standby: "Standby",
        concluida: "Concluída",
        concluido: "Concluída",
    }[stage.estado] || stage.estado;
    const badge = makeElement("span", `staff-stage-state stage-${stage.estado}`, stateLabel);
    heading.append(title, badge);
    item.append(heading);
    if (stage.responsavel) {
        item.append(makeElement("p", "staff-stage-owner", `Responsável: ${stage.responsavel}`));
    }

    const actions = makeElement("div", "staff-stage-actions");
    const isAssignedToUser = stage.responsavel_id === currentUser.id;
    const addAction = (label, action, className = "") => {
        const button = makeElement("button", `portal-small-button ${className}`, label);
        button.type = "button";
        button.addEventListener("click", () => runStageAction(workId, stage, action, button));
        actions.append(button);
    };

    if (canAct && stage.estado === "pendente") {
        addAction("Assumir etapa", "assumir");
    } else if (canAct && stage.estado === "em_progresso" && isAssignedToUser) {
        addAction("Concluir etapa", "concluir", "portal-small-button-primary");
        addAction("Cancelar etapa", "cancelar");
        addAction("Standby", "standby");
    } else if (canAct && stage.estado === "standby" && isAssignedToUser) {
        addAction("Retomar etapa", "retomar", "portal-small-button-primary");
    }
    if (actions.childElementCount) {
        item.append(actions);
    }
    return item;
}

async function runStageAction(workId, stage, action, button) {
    let justification;
    if (action === "standby") {
        justification = window.prompt("Indica o motivo para colocar a etapa em standby:");
        if (justification === null) {
            return;
        }
        justification = justification.trim();
        if (!justification) {
            setNotice("É necessário indicar o motivo para colocar a etapa em standby.", true);
            return;
        }
    }
    button.disabled = true;
    setNotice("A atualizar a etapa…");
    try {
        const body = { acao: action, etapa_id: stage.id };
        if (justification) {
            body.justificacao = justification;
        }
        await apiRequest(`/api/v1/trabalhos/${workId}/execucao/etapa/`, {
            method: "POST",
            body,
        });
        await loadPortal();
        setNotice("Etapa atualizada.");
    } catch (error) {
        button.disabled = false;
        setNotice(error.message || "Não foi possível atualizar a etapa.", true);
    }
}

function renderExecution(work, execution, target, readOnly = false) {
    target.replaceChildren();
    const header = makeElement("header", "staff-detail-header");
    const status = makeElement("span", `status-pill ${statusTone(work.estado)}`, work.estado || "Sem estado");
    const reference = makeElement("small", "", `#TR ${work.id}`);
    const title = makeElement("h2", "", work.tipo_trabalho_nome || work.natureza || "Trabalho");
    const subtitle = makeElement("p", "", `${work.natureza || "Natureza não indicada"} · ${work.dentes?.length || 0} dentes`);
    header.append(status, reference, title, subtitle);
    target.append(header);

    const details = makeElement("div", "staff-detail-grid");
    details.append(
        renderKeyValue("PACIENTE", work.paciente_nome),
        renderKeyValue("CLÍNICA", work.cliente_nome),
        renderKeyValue("PRAZO", formatDate(work.data_limite, "Sem prazo")),
        renderKeyValue("PRÓXIMA CONSULTA", formatDate(work.data_proxima_consulta, "Sem data")),
    );
    addSection(target, "Dados do trabalho", details);

    const stages = makeElement("div", "staff-stage-list");
    const stageList = execution.etapas || [];
    if (stageList.length) {
        stageList.forEach((stage) => stages.append(renderStage(stage, work.id, !readOnly)));
    } else {
        stages.append(makeElement("p", "portal-empty-state", "Ainda não existem etapas configuradas para este trabalho."));
    }
    addSection(target, "Etapas", stages);

    const resources = makeElement("div", "staff-resource-grid");
    resources.append(
        makeResourceCard("Notas internas", (execution.notas || []).filter((note) => !note.visivel_cliente).length),
        makeResourceCard("Ficheiros", (execution.ficheiros || []).length),
        makeResourceCard("Odontograma", (work.dentes || []).length, "dentes"),
    );
    addSection(target, "Recursos do trabalho", resources);

    const history = makeElement("div", "staff-history-list");
    const historyItems = execution.historico || [];
    if (historyItems.length) {
        historyItems.forEach((entry) => {
            const row = makeElement("div", "staff-history-item");
            row.append(
                makeElement("strong", "", entry.etapa),
                makeElement("span", "", `${entry.resultado} · ${entry.colaborador}`),
                makeElement("small", "", formatDate(entry.iniciada_em, "Data não registada")),
            );
            history.append(row);
        });
    } else {
        history.append(makeElement("p", "portal-empty-state", "Ainda não existe histórico de execução."));
    }
    addSection(target, "Histórico de etapas", history);

    const notes = makeElement("div", "staff-note-list");
    const internalNotes = (execution.notas || []).filter((note) => !note.visivel_cliente);
    if (internalNotes.length) {
        internalNotes.forEach((note) => {
            const row = makeElement("article", "staff-note-item");
            row.append(
                makeElement("p", "", note.conteudo),
                makeElement("small", "", `${note.autor} · ${formatDate(note.criada_em?.slice(0, 10), "Data não registada")}`),
            );
            notes.append(row);
        });
    } else {
        notes.append(makeElement("p", "portal-empty-state", "Não existem notas internas para este trabalho."));
    }
    addSection(target, "Notas internas", notes);

    const files = makeElement("div", "staff-file-list");
    const fileItems = execution.ficheiros || [];
    if (fileItems.length) {
        fileItems.forEach((file) => {
            const row = makeElement("div", "staff-file-item");
            row.append(
                makeElement("span", "staff-file-icon", "▤"),
                makeElement("span", "", file.nome),
                makeElement("small", "", file.visivel_cliente ? "Partilhado" : "Interno"),
            );
            files.append(row);
        });
    } else {
        files.append(makeElement("p", "portal-empty-state", "Não existem ficheiros associados."));
    }
    addSection(target, "Ficheiros autorizados", files);
}

function makeResourceCard(label, count, suffix = "") {
    const card = makeElement("div", "staff-resource-card");
    card.append(
        makeElement("span", "staff-resource-icon", label === "Odontograma" ? "◎" : "▤"),
        makeElement("strong", "", label),
        makeElement("small", "", `${count}${suffix ? ` ${suffix}` : ""}`),
    );
    return card;
}

function renderTeamNotes(work, execution, target) {
    target.replaceChildren();
    const heading = makeElement("header", "staff-detail-header");
    heading.append(
        makeElement("span", "portal-kicker", `TRABALHO #${work.id}`),
        makeElement("h2", "", work.tipo_trabalho_nome || work.natureza || "Trabalho"),
        makeElement("p", "", work.paciente_nome || "Paciente por identificar"),
    );
    target.append(heading);
    const notes = makeElement("div", "staff-note-list");
    const internalNotes = (execution.notas || []).filter((note) => !note.visivel_cliente);
    if (internalNotes.length) {
        internalNotes.forEach((note) => {
            const row = makeElement("article", "staff-note-item");
            row.append(
                makeElement("p", "", note.conteudo),
                makeElement("small", "", `${note.autor} · ${formatDate(note.criada_em?.slice(0, 10), "Data não registada")}`),
            );
            notes.append(row);
        });
    } else {
        notes.append(makeElement("p", "portal-empty-state", "Não existem notas internas para este trabalho."));
    }
    addSection(target, "Notas internas", notes);
    const files = makeElement("div", "staff-file-list");
    const internalFiles = (execution.ficheiros || []).filter((file) => !file.visivel_cliente);
    if (internalFiles.length) {
        internalFiles.forEach((file) => files.append(makeElement("p", "staff-file-item", file.nome)));
    } else {
        files.append(makeElement("p", "portal-empty-state", "Não existem ficheiros internos."));
    }
    addSection(target, "Ficheiros internos", files);

    const form = makeElement("form", "staff-note-compose");
    const label = makeElement("label", "", "Adicionar nota interna");
    const textarea = makeElement("textarea", "portal-input");
    textarea.rows = 3;
    textarea.maxLength = 5000;
    textarea.required = true;
    textarea.name = "conteudo";
    label.append(textarea);
    const submit = makeElement("button", "portal-small-button portal-small-button-primary", "Guardar nota");
    submit.type = "submit";
    form.append(label, submit);
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const content = textarea.value.trim();
        if (!content) {
            setNotice("Escreve o conteúdo da nota antes de guardar.", true);
            return;
        }
        submit.disabled = true;
        try {
            await apiRequest(`/api/v1/trabalhos/${work.id}/execucao/`, {
                method: "POST",
                body: { conteudo: content, visivel_cliente: false },
            });
            await selectNotesWork(work);
            setNotice("Nota interna guardada.");
        } catch (error) {
            submit.disabled = false;
            setNotice(error.message || "Não foi possível guardar a nota.", true);
        }
    });
    addSection(target, "Nova nota", form);
}

async function selectActiveWork(work, updateList = true) {
    selectedWorkId = work.id;
    if (updateList) {
        renderWorkList(activeList, activeWorks, selectedWorkId, selectActiveWork, "Não existem trabalhos operacionais.");
    }
    activeDetail.replaceChildren(makeElement("p", "portal-empty-state", "A carregar detalhe do trabalho…"));
    try {
        const [detail, execution] = await Promise.all([
            apiRequest(`/api/v1/trabalhos/${work.id}/`),
            apiRequest(`/api/v1/trabalhos/${work.id}/execucao/`),
        ]);
        renderExecution(detail, execution, activeDetail);
        if (selectedNotesWorkId === work.id) {
            renderWorkList(
                notesWorkList,
                activeWorks,
                selectedNotesWorkId,
                selectNotesWork,
                "Não existem trabalhos operacionais.",
            );
            renderTeamNotes(detail, execution, notesDetail);
        }
    } catch (error) {
        activeDetail.replaceChildren(makeElement("p", "portal-notice-error", error.message || "Não foi possível carregar o trabalho."));
    }
}

async function selectCompletedWork(work) {
    selectedCompletedId = work.id;
    renderWorkList(
        completedList,
        completedWorks,
        selectedCompletedId,
        selectCompletedWork,
        "Ainda não existem trabalhos concluídos.",
    );
    completedDetail.replaceChildren(makeElement("p", "portal-empty-state", "A carregar detalhe do trabalho…"));
    try {
        const [detail, execution] = await Promise.all([
            apiRequest(`/api/v1/trabalhos/${work.id}/`),
            apiRequest(`/api/v1/trabalhos/${work.id}/execucao/`),
        ]);
        renderExecution(detail, execution, completedDetail, true);
    } catch (error) {
        completedDetail.replaceChildren(makeElement("p", "portal-notice-error", error.message || "Não foi possível carregar o histórico."));
    }
}

async function selectNotesWork(work) {
    selectedNotesWorkId = work.id;
    renderWorkList(
        notesWorkList,
        activeWorks,
        selectedNotesWorkId,
        selectNotesWork,
        "Não existem trabalhos operacionais.",
    );
    notesDetail.replaceChildren(makeElement("p", "portal-empty-state", "A carregar notas…"));
    try {
        const [detail, execution] = await Promise.all([
            apiRequest(`/api/v1/trabalhos/${work.id}/`),
            apiRequest(`/api/v1/trabalhos/${work.id}/execucao/`),
        ]);
        renderTeamNotes(detail, execution, notesDetail);
    } catch (error) {
        notesDetail.replaceChildren(makeElement("p", "portal-notice-error", error.message || "Não foi possível carregar as notas."));
    }
}

async function loadPortal() {
    const refresh = document.querySelector("#staff-refresh");
    refresh.disabled = true;
    setNotice("A carregar trabalhos…");
    try {
        currentUser = await apiRequest("/api/v1/auth/me/");
        if (currentUser.perfil !== "colaborador") {
            const destinations = {
                administrador: "/dashboard/",
                cliente: "/cliente/",
            };
            window.location.replace(destinations[currentUser.perfil] || "/");
            return;
        }
        updateUser(currentUser);
        const [activeResult, completedResult] = await Promise.all([
            apiRequest("/api/v1/trabalhos/"),
            apiRequest("/api/v1/trabalhos/realizados/"),
        ]);
        activeWorks = getArray(activeResult);
        completedWorks = getArray(completedResult);
        document.querySelector("#staff-visible-count").textContent =
            `${activeWorks.length} ${activeWorks.length === 1 ? "trabalho visível" : "trabalhos visíveis"}`;
        renderWorkList(activeList, activeWorks, selectedWorkId, selectActiveWork, "Não existem trabalhos operacionais.");
        renderWorkList(completedList, completedWorks, selectedCompletedId, selectCompletedWork, "Ainda não existem trabalhos concluídos.");
        renderWorkList(notesWorkList, activeWorks, selectedNotesWorkId, selectNotesWork, "Não existem trabalhos operacionais.");

        if (selectedWorkId && activeWorks.some((work) => work.id === selectedWorkId)) {
            await selectActiveWork(activeWorks.find((work) => work.id === selectedWorkId), false);
        } else if (activeWorks.length) {
            await selectActiveWork(activeWorks[0], false);
        } else {
            activeDetail.replaceChildren(makeElement("p", "portal-empty-state", "Não existem trabalhos operacionais."));
        }
        if (selectedCompletedId && completedWorks.some((work) => work.id === selectedCompletedId)) {
            await selectCompletedWork(completedWorks.find((work) => work.id === selectedCompletedId));
        }
        if (selectedNotesWorkId && activeWorks.some((work) => work.id === selectedNotesWorkId)) {
            await selectNotesWork(activeWorks.find((work) => work.id === selectedNotesWorkId));
        }
        setNotice("");
    } catch (error) {
        setNotice(error.message || "Não foi possível carregar a área do colaborador.", true);
    } finally {
        refresh.disabled = false;
    }
}

loadPortal();
