import { apiRequest, clearSession } from "./api.js";
import { formatDate, statusTone } from "./admin-ui.js";

const notice = document.querySelector("#client-notice");
const navButtons = [...document.querySelectorAll("[data-client-view-button]")];
const clientViews = [...document.querySelectorAll("[data-client-view]")];
let currentUser;
let profile;
let works = [];
let messages = [];
let selectedWorkId = null;
const selectedMaterials = new Map();
const selectedTeeth = new Set();

document.querySelector("#client-logout").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

navButtons.forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.clientViewButton));
});

document.querySelector("#client-order-form").addEventListener("submit", submitOrder);
document.querySelector("#client-order-cancel").addEventListener("click", () => showView("overview"));
document.querySelector("#client-order-type-tabs").addEventListener("click", (event) => {
    const button = event.target.closest("[data-type-id]");
    if (button) {
        selectWorkType(button.dataset.typeId);
    }
});
document.querySelector("#client-order-nature-toggle").addEventListener("click", (event) => {
    const button = event.target.closest("[data-nature]");
    if (!button) {
        return;
    }
    document.querySelector("#client-order-nature").value = button.dataset.nature;
    document.querySelectorAll("#client-order-nature-toggle [data-nature]").forEach((option) => {
        const selected = option === button;
        option.classList.toggle("selected", selected);
        option.setAttribute("aria-pressed", String(selected));
    });
});
document.querySelector("#client-order-add-material").addEventListener("click", addSelectedMaterial);
document.querySelector("#client-order-material-select").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        addSelectedMaterial();
    }
});
document.querySelector("#client-message-form").addEventListener("submit", submitMessage);
document.querySelector("#client-billing-form").addEventListener("submit", saveBillingProfile);
document.querySelector("#client-all-orders").addEventListener("click", handleOrderClick);
document.querySelector("#client-overview-orders").addEventListener("click", handleOrderClick);

function showView(name) {
    navButtons.forEach((button) => {
        const selected = button.dataset.clientViewButton === name;
        button.classList.toggle("active", selected);
        button.setAttribute("aria-current", selected ? "page" : "false");
    });
    clientViews.forEach((view) => {
        view.hidden = view.dataset.clientView !== name;
    });
    const titles = {
        overview: "Visão Geral",
        "new-order": "Novo Pedido",
        orders: "Os meus Pedidos",
        messages: "Mensagens",
        billing: "Dados de Faturação",
    };
    document.querySelector("#client-page-title").textContent = titles[name];
    document.querySelector("#client-breadcrumb").textContent = titles[name].toLocaleUpperCase("pt-PT");
    setNotice("");
    if (name === "messages") {
        markIncomingMessagesRead();
    }
}

function setNotice(message, isError = false) {
    notice.textContent = message;
    notice.classList.toggle("portal-notice-error", isError);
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

function getArray(data) {
    if (Array.isArray(data)) {
        return data;
    }
    return Array.isArray(data?.results) ? data.results : [];
}

function initials(name, fallback) {
    const words = (name || fallback || "").trim().split(/\s+/).filter(Boolean);
    return words.slice(0, 2).map((word) => word[0]).join("").toLocaleUpperCase("pt-PT") || "CL";
}

function updateProfileUI() {
    const clinicName = profile.nome || "A tua clínica";
    const email = currentUser.email || "";
    document.querySelector("#client-user-name").textContent = clinicName;
    document.querySelector("#client-user-email").textContent = email;
    document.querySelector("#client-greeting-name").textContent = clinicName;
    document.querySelector("#client-clinic-name").textContent = clinicName;
    document.querySelector("#client-clinic-tag").textContent = clinicName.toLocaleUpperCase("pt-PT");
    document.querySelector("#client-order-clinic").value = clinicName;
    const avatar = initials(clinicName, email);
    document.querySelector("#client-avatar").textContent = avatar;
    const form = document.querySelector("#client-billing-form");
    for (const field of ["nome", "nif", "email_contacto", "telefone", "morada"]) {
        form.elements.namedItem(field).value = profile[field] || "";
    }
}

function updateStats() {
    const completed = new Set(["Concluído", "Entregue", "concluido", "cancelado"]);
    const activeWorks = works.filter((work) => !completed.has(work.estado));
    const processingWorks = works.filter((work) =>
        ["Em Processamento", "Em Espera"].includes(work.estado),
    );
    const unread = messages.filter((message) =>
        message.destinatario_id === currentUser.id && !message.lida_em,
    );
    document.querySelector("#client-active-total").textContent = String(activeWorks.length);
    document.querySelector("#client-processing-total").textContent = String(processingWorks.length);
    document.querySelector("#client-message-total").textContent = String(unread.length).padStart(2, "0");

    const pending = works.filter((work) => work.estado === "Em Avaliação").length;
    const pendingBadge = document.querySelector("#client-pending-count");
    pendingBadge.hidden = pending === 0;
    pendingBadge.textContent = String(pending);
    const unreadBadge = document.querySelector("#client-unread-count");
    unreadBadge.hidden = unread.length === 0;
    unreadBadge.textContent = String(unread.length);
}

function createWorkRow(work) {
    const row = makeElement("tr");
    const patientCell = makeElement("td");
    const patient = makeElement("strong", "client-order-patient", work.paciente_nome || "Paciente por identificar");
    const description = makeElement(
        "small",
        "",
        `#TR ${work.id} · ${work.tipo_trabalho_nome || work.natureza || "Trabalho"}`,
    );
    patientCell.append(patient, description);
    const stateCell = makeElement("td");
    stateCell.append(makeElement("span", `status-pill ${statusTone(work.estado)}`, work.estado || "Sem estado"));
    const consultationCell = makeElement(
        "td",
        "",
        formatDate(work.data_proxima_consulta, "Sem data registada"),
    );
    const actionCell = makeElement("td");
    const openButton = makeElement("button", "client-order-open", "›");
    openButton.type = "button";
    openButton.dataset.workId = String(work.id);
    openButton.setAttribute("aria-label", `Ver trabalho ${work.id}`);
    actionCell.append(openButton);
    row.append(patientCell, stateCell, consultationCell, actionCell);
    return row;
}

function renderOrders() {
    for (const selector of ["#client-overview-orders", "#client-all-orders"]) {
        const body = document.querySelector(selector);
        body.replaceChildren();
        if (works.length === 0) {
            const row = makeElement("tr");
            row.append(makeElement("td", "portal-table-placeholder", "Ainda não existem pedidos associados à tua clínica."));
            row.firstElementChild.colSpan = 4;
            body.append(row);
            continue;
        }
        works.forEach((work) => body.append(createWorkRow(work)));
    }
}

function handleOrderClick(event) {
    const button = event.target.closest("[data-work-id]");
    if (!button) {
        return;
    }
    const work = works.find((item) => item.id === Number(button.dataset.workId));
    if (work) {
        showOrderDetail(work);
    }
}

async function showOrderDetail(work) {
    selectedWorkId = work.id;
    const detail = document.querySelector("#client-order-detail");
    detail.hidden = false;
    detail.replaceChildren(makeElement("p", "portal-empty-state", "A carregar detalhe do pedido…"));
    let sharedContent;
    try {
        sharedContent = await apiRequest(`/api/v1/trabalhos/${work.id}/partilhado/`);
    } catch (error) {
        detail.replaceChildren(makeElement("p", "portal-notice-error", error.message || "Não foi possível carregar o pedido."));
        return;
    }
    if (selectedWorkId !== work.id) {
        return;
    }
    detail.replaceChildren();
    const heading = makeElement("div", "portal-card-heading");
    const copy = makeElement("div");
    copy.append(
        makeElement("p", "portal-kicker", `TRABALHO #${work.id}`),
        makeElement("h2", "", work.tipo_trabalho_nome || work.natureza || "Trabalho"),
        makeElement("p", "", work.paciente_nome || "Paciente por identificar"),
    );
    heading.append(copy, makeElement("span", `status-pill ${statusTone(work.estado)}`, work.estado || "Sem estado"));
    detail.append(heading);
    const grid = makeElement("div", "client-order-detail-grid");
    const values = [
        ["Natureza", work.natureza],
        ["Materiais", (work.materiais || []).join(", ")],
        ["Cor", work.cor],
        ["Próxima consulta", formatDate(work.data_proxima_consulta, "Sem data registada")],
        ["Prazo de entrega", formatDate(work.data_limite, "Sem prazo registado")],
        ["Observações", work.observacoes],
    ];
    values.forEach(([label, value]) => {
        const item = makeElement("div", "staff-detail-field");
        item.append(makeElement("small", "", label), makeElement("strong", "", value || "—"));
        grid.append(item);
    });
    detail.append(grid);

    const sharedNotes = makeElement("div", "staff-note-list");
    if ((sharedContent.notas || []).length) {
        sharedContent.notas.forEach((note) => {
            const item = makeElement("article", "staff-note-item");
            item.append(
                makeElement("p", "", note.conteudo),
                makeElement("small", "", `${note.autor} · ${formatDate(note.criada_em?.slice(0, 10), "Data não registada")}`),
            );
            sharedNotes.append(item);
        });
    } else {
        sharedNotes.append(makeElement("p", "portal-empty-state", "Ainda não existem notas partilhadas."));
    }
    detail.append(makePortalDetailSection("Notas do laboratório", sharedNotes));

    const sharedFiles = makeElement("div", "staff-file-list");
    if ((sharedContent.ficheiros || []).length) {
        sharedContent.ficheiros.forEach((file) => {
            const item = makeElement("div", "staff-file-item");
            const download = makeElement("button", "portal-small-button", `Transferir · ${file.nome}`);
            download.type = "button";
            download.addEventListener("click", () => downloadSharedFile(file));
            item.append(makeElement("span", "staff-file-icon", "▤"), download);
            sharedFiles.append(item);
        });
    } else {
        sharedFiles.append(makeElement("p", "portal-empty-state", "Ainda não existem ficheiros partilhados."));
    }
    detail.append(makePortalDetailSection("Ficheiros partilhados", sharedFiles));
    if (selectedWorkId === work.id) {
        detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
}

function makePortalDetailSection(title, content) {
    const section = makeElement("section", "staff-detail-section");
    section.append(makeElement("h3", "", title), content);
    return section;
}

async function downloadSharedFile(file) {
    try {
        const blob = await apiRequest(file.url, { responseType: "blob" });
        const objectUrl = URL.createObjectURL(blob);
        const link = makeElement("a");
        link.href = objectUrl;
        link.download = file.nome;
        document.body.append(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (error) {
        setNotice(error.message || "Não foi possível transferir o ficheiro.", true);
    }
}

function selectWorkType(typeId) {
    document.querySelector("#client-order-type-id").value = typeId;
    document.querySelectorAll("#client-order-type-tabs [data-type-id]").forEach((button) => {
        const selected = button.dataset.typeId === typeId;
        button.classList.toggle("selected", selected);
        button.setAttribute("aria-pressed", String(selected));
    });
}

function renderMaterials() {
    const container = document.querySelector("#client-order-selected-materials");
    container.replaceChildren();
    for (const [id, name] of selectedMaterials) {
        const chip = makeElement("span", "selected-item");
        const label = makeElement("span", "", name);
        const remove = makeElement("button", "", "×");
        remove.type = "button";
        remove.setAttribute("aria-label", `Remover ${name}`);
        remove.addEventListener("click", () => {
            selectedMaterials.delete(id);
            renderMaterials();
        });
        chip.append(label, remove);
        container.append(chip);
    }
}

function addSelectedMaterial() {
    const select = document.querySelector("#client-order-material-select");
    const option = select.selectedOptions[0];
    if (!option || !option.value) {
        select.focus();
        return;
    }
    selectedMaterials.set(Number(option.value), option.textContent);
    select.value = "";
    renderMaterials();
}

function buildClientOdontogram() {
    const odontogram = document.querySelector("#client-order-odontogram");
    const upper = [18,17,16,15,14,13,12,11,21,22,23,24,25,26,27,28];
    const lower = [48,47,46,45,44,43,42,41,31,32,33,34,35,36,37,38];

    for (const rowNumbers of [upper, lower]) {
        const row = makeElement("div", "odontogram-row");
        for (const number of rowNumbers) {
            const button = makeElement("button", "tooth");
            button.type = "button";
            button.dataset.tooth = String(number);
            button.setAttribute("aria-label", `Dente ${number}`);
            button.setAttribute("aria-pressed", "false");
            button.title = `Dente ${number}`;
            button.innerHTML = `<span class="tooth-number">${number}</span><span class="tooth-shape" aria-hidden="true"></span>`;
            button.addEventListener("click", () => {
                if (selectedTeeth.has(number)) {
                    selectedTeeth.delete(number);
                    button.classList.remove("selected");
                    button.setAttribute("aria-pressed", "false");
                } else {
                    selectedTeeth.add(number);
                    button.classList.add("selected");
                    button.setAttribute("aria-pressed", "true");
                }
            });
            row.append(button);
        }
        odontogram.append(row);
    }

    document.querySelector("#client-order-clear-teeth").addEventListener("click", () => {
        selectedTeeth.clear();
        odontogram.querySelectorAll(".tooth.selected").forEach((button) => {
            button.classList.remove("selected");
            button.setAttribute("aria-pressed", "false");
        });
    });
}

buildClientOdontogram();

function renderCatalog(catalog) {
    const typeTabs = document.querySelector("#client-order-type-tabs");
    typeTabs.replaceChildren();
    (catalog.tipos_trabalho || []).forEach((item) => {
        const button = makeElement("button", "", item.nome);
        button.type = "button";
        button.dataset.typeId = String(item.id);
        button.setAttribute("aria-pressed", "false");
        typeTabs.append(button);
    });
    const materialSelect = document.querySelector("#client-order-material-select");
    materialSelect.replaceChildren();
    materialSelect.append(new Option("Selecionar material", ""));
    (catalog.materiais || []).forEach((item) => {
        materialSelect.append(new Option(item.nome, String(item.id)));
    });
}

function renderMessageThread() {
    const thread = document.querySelector("#client-message-thread");
    thread.replaceChildren();
    if (messages.length === 0) {
        thread.append(makeElement("p", "portal-empty-state", "Ainda não existem mensagens. Envia uma mensagem para iniciar a conversa."));
        return;
    }
    messages.forEach((message) => {
        const isOwn = message.remetente_id === currentUser.id;
        const item = makeElement("article", `client-message-bubble${isOwn ? " own" : ""}`);
        const sender = isOwn ? "Tu" : "Laboratório";
        const date = new Intl.DateTimeFormat("pt-PT", {
            dateStyle: "medium",
            timeStyle: "short",
        }).format(new Date(message.enviada_em));
        item.append(
            makeElement("small", "client-message-meta", `${sender} · ${date}`),
            makeElement("p", "", message.conteudo),
        );
        if (message.trabalho_id) {
            item.append(makeElement("small", "client-message-work", `Trabalho #${message.trabalho_id}`));
        }
        thread.append(item);
    });
    thread.scrollTop = thread.scrollHeight;
}

function renderMessageWorkChoices() {
    const select = document.querySelector("#client-message-work");
    select.replaceChildren(makeElement("option", "", "Mensagem geral"));
    select.firstElementChild.value = "";
    works.forEach((work) => {
        const option = makeElement("option", "", `#${work.id} · ${work.paciente_nome}`);
        option.value = String(work.id);
        select.append(option);
    });
}

async function markIncomingMessagesRead() {
    const unread = messages.filter((message) =>
        message.destinatario_id === currentUser.id && !message.lida_em,
    );
    if (unread.length === 0) {
        return;
    }
    try {
        await Promise.all(unread.map((message) =>
            apiRequest(`/api/v1/cliente/mensagens/${message.id}/ler/`, { method: "POST" }),
        ));
        messages = getArray(await apiRequest("/api/v1/cliente/mensagens/"));
        renderMessageThread();
        updateStats();
    } catch (error) {
        setNotice(error.message || "Não foi possível atualizar o estado das mensagens.", true);
    }
}

async function submitOrder(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = document.querySelector("#client-order-submit");
    const formData = new FormData(form);
    const typeId = document.querySelector("#client-order-type-id").value;
    if (!typeId) {
        setNotice("Seleciona o tipo de trabalho.", true);
        document.querySelector("#client-order-type-tabs [data-type-id]")?.focus();
        return;
    }
    const age = formData.get("paciente_idade");
    const body = {
        paciente_nome: formData.get("paciente_nome"),
        paciente_idade: age ? Number(age) : null,
        paciente_sexo: formData.get("paciente_sexo"),
        tipo_trabalho_id: Number(typeId),
        natureza: document.querySelector("#client-order-nature").value,
        material_ids: [...selectedMaterials.keys()],
        dentes: [...selectedTeeth].sort((a, b) => a - b),
        cor: formData.get("cor"),
        observacoes: formData.get("observacoes"),
        data_proxima_consulta: formData.get("data_proxima_consulta") || null,
        data_limite: formData.get("data_limite") || null,
        prioridade: formData.get("prioridade"),
    };
    submit.disabled = true;
    setNotice("A enviar o pedido…");
    try {
        await apiRequest("/api/v1/cliente/pedidos/", { method: "POST", body });
        form.reset();
        selectedMaterials.clear();
        renderMaterials();
        selectedTeeth.clear();
        document.querySelectorAll("#client-order-odontogram .tooth.selected").forEach((button) => {
            button.classList.remove("selected");
            button.setAttribute("aria-pressed", "false");
        });
        document.querySelector("#client-order-type-id").value = "";
        document.querySelectorAll("#client-order-type-tabs [data-type-id]").forEach((button) => {
            button.classList.remove("selected");
            button.setAttribute("aria-pressed", "false");
        });
        document.querySelectorAll("#client-order-nature-toggle [data-nature]").forEach((button) => {
            const selected = button.dataset.nature === "Digital";
            button.classList.toggle("selected", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
        await loadPortalData();
        showView("orders");
        setNotice("Pedido enviado e registado como “Em Avaliação”.");
    } catch (error) {
        setNotice(error.message || "Não foi possível enviar o pedido.", true);
    } finally {
        submit.disabled = false;
    }
}

async function submitMessage(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = document.querySelector("#client-message-submit");
    const formData = new FormData(form);
    const body = { conteudo: formData.get("conteudo") };
    if (formData.get("trabalho_id")) {
        body.trabalho_id = Number(formData.get("trabalho_id"));
    }
    submit.disabled = true;
    setNotice("A enviar mensagem…");
    try {
        await apiRequest("/api/v1/cliente/mensagens/", { method: "POST", body });
        form.elements.namedItem("conteudo").value = "";
        messages = getArray(await apiRequest("/api/v1/cliente/mensagens/"));
        renderMessageThread();
        updateStats();
        setNotice("Mensagem enviada.");
    } catch (error) {
        setNotice(error.message || "Não foi possível enviar a mensagem.", true);
    } finally {
        submit.disabled = false;
    }
}

async function saveBillingProfile(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = document.querySelector("#client-billing-submit");
    const formData = new FormData(form);
    const body = Object.fromEntries(
        ["nome", "nif", "email_contacto", "telefone", "morada"]
            .map((field) => [field, formData.get(field)]),
    );
    submit.disabled = true;
    setNotice("A guardar dados de faturação…");
    try {
        profile = await apiRequest("/api/v1/cliente/perfil/", { method: "PATCH", body });
        updateProfileUI();
        setNotice("Dados de faturação guardados.");
    } catch (error) {
        setNotice(error.message || "Não foi possível guardar os dados.", true);
    } finally {
        submit.disabled = false;
    }
}

async function loadPortalData() {
    const [profileResult, worksResult, messagesResult, catalog] = await Promise.all([
        apiRequest("/api/v1/cliente/perfil/"),
        apiRequest("/api/v1/trabalhos/"),
        apiRequest("/api/v1/cliente/mensagens/"),
        apiRequest("/api/v1/cliente/catalogo/"),
    ]);
    profile = profileResult;
    works = getArray(worksResult);
    messages = getArray(messagesResult);
    updateProfileUI();
    renderCatalog(catalog);
    renderOrders();
    renderMessageThread();
    renderMessageWorkChoices();
    updateStats();
}

async function loadPortal() {
    setNotice("A carregar os teus dados…");
    try {
        currentUser = await apiRequest("/api/v1/auth/me/");
        if (currentUser.perfil !== "cliente") {
            const destinations = {
                administrador: "/dashboard/",
                colaborador: "/colaborador/",
            };
            window.location.replace(destinations[currentUser.perfil] || "/");
            return;
        }
        await loadPortalData();
        setNotice("");
    } catch (error) {
        setNotice(error.message || "Não foi possível carregar o portal do cliente.", true);
    }
}

loadPortal();
