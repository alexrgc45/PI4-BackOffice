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

document.querySelector("#client-logout").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

navButtons.forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.clientViewButton));
});

document.querySelector("#client-order-form").addEventListener("submit", submitOrder);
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

function renderCatalog(catalog) {
    const typeSelect = document.querySelector("#client-order-type");
    typeSelect.replaceChildren(makeElement("option", "", "Seleciona o tipo de trabalho"));
    typeSelect.firstElementChild.value = "";
    (catalog.tipos_trabalho || []).forEach((item) => {
        const option = makeElement("option", "", item.nome);
        option.value = String(item.id);
        typeSelect.append(option);
    });
    const materialSelect = document.querySelector("#client-order-materials");
    materialSelect.replaceChildren();
    (catalog.materiais || []).forEach((item) => {
        const option = makeElement("option", "", item.nome);
        option.value = String(item.id);
        materialSelect.append(option);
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
    const age = formData.get("paciente_idade");
    const teethValue = String(formData.get("dentes") || "").trim();
    const teeth = teethValue
        ? teethValue.split(",").map((value) => Number(value.trim()))
        : [];
    const materials = [...document.querySelector("#client-order-materials").selectedOptions]
        .map((option) => Number(option.value));
    const body = {
        paciente_nome: formData.get("paciente_nome"),
        paciente_idade: age ? Number(age) : null,
        paciente_sexo: formData.get("paciente_sexo"),
        tipo_trabalho_id: Number(formData.get("tipo_trabalho_id")),
        natureza: formData.get("natureza"),
        material_ids: materials,
        dentes: teeth,
        cor: formData.get("cor"),
        observacoes: formData.get("observacoes"),
        data_proxima_consulta: formData.get("data_proxima_consulta") || null,
    };
    submit.disabled = true;
    setNotice("A enviar o pedido…");
    try {
        await apiRequest("/api/v1/cliente/pedidos/", { method: "POST", body });
        form.reset();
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
