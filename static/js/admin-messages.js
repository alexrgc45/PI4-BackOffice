import { apiRequest, clearSession } from "./api.js";
import { formatDate } from "./admin-ui.js";

const threadList = document.querySelector("#admin-message-threads");
const messageThread = document.querySelector("#admin-message-thread");
const statusMessage = document.querySelector("#admin-messages-status");
const form = document.querySelector("#admin-message-form");
const sendButton = document.querySelector("#admin-message-send");
let currentUser;
let messages = [];
let threads = [];
let selectedClientId = null;
let works = [];

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});
document.querySelector("#admin-messages-refresh").addEventListener("click", loadPage);
form.addEventListener("submit", sendReply);
threadList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-client-id]");
    if (button) {
        openThread(Number(button.dataset.clientId));
    }
});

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

function setStatus(text, isError = false) {
    statusMessage.textContent = text;
    statusMessage.classList.toggle("dashboard-status-error", isError);
}

function otherParticipant(message) {
    return message.remetente_id === currentUser.id
        ? { id: message.destinatario_id, email: message.destinatario_email }
        : { id: message.remetente_id, email: message.remetente_email };
}

function groupThreads() {
    const grouped = new Map();
    messages.forEach((message) => {
        const client = otherParticipant(message);
        if (!grouped.has(client.id)) {
            grouped.set(client.id, { id: client.id, email: client.email, messages: [] });
        }
        grouped.get(client.id).messages.push(message);
    });
    threads = [...grouped.values()].sort((left, right) => {
        const leftLatest = left.messages[left.messages.length - 1]?.enviada_em || "";
        const rightLatest = right.messages[right.messages.length - 1]?.enviada_em || "";
        return rightLatest.localeCompare(leftLatest);
    });
}

function renderThreadList() {
    threadList.replaceChildren();
    document.querySelector("#admin-message-count").textContent = String(threads.length);
    if (threads.length === 0) {
        threadList.append(makeElement("p", "portal-empty-state", "Ainda não existem conversas."));
        return;
    }
    threads.forEach((thread) => {
        const button = makeElement("button", "admin-message-thread-link");
        button.type = "button";
        button.dataset.clientId = String(thread.id);
        button.classList.toggle("active", thread.id === selectedClientId);
        const unread = thread.messages.filter((message) =>
            message.destinatario_id === currentUser.id && !message.lida_em,
        ).length;
        const latest = thread.messages[thread.messages.length - 1];
        button.append(
            makeElement("strong", "", thread.email || `Cliente #${thread.id}`),
            makeElement("span", "", latest?.conteudo || ""),
            makeElement("small", "", formatDate(latest?.enviada_em?.slice(0, 10), "Sem mensagens")),
        );
        if (unread) {
            button.append(makeElement("span", "portal-nav-count", String(unread)));
        }
        threadList.append(button);
    });
}

function renderConversation(thread) {
    const heading = document.querySelector("#admin-conversation-heading");
    heading.replaceChildren(
        makeElement("h2", "", thread.email || `Cliente #${thread.id}`),
        makeElement("p", "", `${thread.messages.length} ${thread.messages.length === 1 ? "mensagem" : "mensagens"}`),
    );
    messageThread.replaceChildren();
    thread.messages.forEach((message) => {
        const own = message.remetente_id === currentUser.id;
        const item = makeElement("article", `admin-message-bubble${own ? " own" : ""}`);
        const sender = own ? "Laboratório" : (message.remetente_email || "Cliente");
        const timestamp = new Date(message.enviada_em);
        const date = Number.isNaN(timestamp.getTime())
            ? "Data indisponível"
            : new Intl.DateTimeFormat("pt-PT", { dateStyle: "medium", timeStyle: "short" }).format(timestamp);
        item.append(
            makeElement("small", "admin-message-meta", `${sender} · ${date}`),
            makeElement("p", "", message.conteudo),
        );
        if (message.trabalho_id) {
            item.append(makeElement("small", "admin-message-work-tag", `Trabalho #${message.trabalho_id}`));
        }
        messageThread.append(item);
    });
    messageThread.scrollTop = messageThread.scrollHeight;
    sendButton.disabled = false;
    renderWorkChoices(thread);
}

function renderWorkChoices(thread) {
    const workSelect = document.querySelector("#admin-message-work");
    const relatedIds = new Set(
        thread.messages.map((message) => message.trabalho_id).filter(Boolean),
    );
    const relatedWorks = works.filter((work) => relatedIds.has(work.id));
    workSelect.replaceChildren(makeElement("option", "", "Mensagem geral"));
    workSelect.firstElementChild.value = "";
    relatedWorks.forEach((work) => {
        const option = makeElement(
            "option",
            "",
            `#${work.id} · ${work.paciente_nome || "Paciente"}`,
        );
        option.value = String(work.id);
        workSelect.append(option);
    });
}

async function openThread(clientId) {
    selectedClientId = clientId;
    const thread = threads.find((item) => item.id === clientId);
    if (!thread) {
        return;
    }
    renderThreadList();
    renderConversation(thread);
    const unread = thread.messages.filter((message) =>
        message.destinatario_id === currentUser.id && !message.lida_em,
    );
    if (unread.length) {
        try {
            await Promise.all(unread.map((message) =>
                apiRequest(`/api/v1/admin/mensagens/${message.id}/ler/`, { method: "POST" }),
            ));
            messages = getArray(await apiRequest("/api/v1/admin/mensagens/"));
            groupThreads();
            renderThreadList();
            const refreshed = threads.find((item) => item.id === clientId);
            if (refreshed) {
                renderConversation(refreshed);
            }
        } catch (error) {
            setStatus(error.message || "Não foi possível marcar as mensagens como lidas.", true);
        }
    }
}

async function sendReply(event) {
    event.preventDefault();
    const thread = threads.find((item) => item.id === selectedClientId);
    if (!thread) {
        setStatus("Seleciona uma conversa antes de responder.", true);
        return;
    }
    const content = document.querySelector("#admin-message-content").value.trim();
    if (!content) {
        setStatus("Escreve uma mensagem antes de enviar.", true);
        return;
    }
    const workId = document.querySelector("#admin-message-work").value;
    const body = {
        destinatario_id: thread.id,
        conteudo: content,
    };
    if (workId) {
        body.trabalho_id = Number(workId);
    }
    sendButton.disabled = true;
    setStatus("A enviar resposta…");
    try {
        await apiRequest("/api/v1/admin/mensagens/", { method: "POST", body });
        document.querySelector("#admin-message-content").value = "";
        await loadMessages(thread.id);
        setStatus("Resposta enviada.");
    } catch (error) {
        sendButton.disabled = false;
        setStatus(error.message || "Não foi possível enviar a resposta.", true);
    }
}

async function loadMessages(keepSelected = selectedClientId) {
    const result = await apiRequest("/api/v1/admin/mensagens/");
    messages = getArray(result);
    groupThreads();
    renderThreadList();
    const nextThread = threads.find((thread) => thread.id === keepSelected) || threads[0];
    if (nextThread) {
        await openThread(nextThread.id);
    } else {
        selectedClientId = null;
        document.querySelector("#admin-conversation-heading").replaceChildren(
            makeElement("h2", "", "Seleciona uma conversa"),
        );
        messageThread.replaceChildren(makeElement("p", "portal-empty-state", "Ainda não existem mensagens."));
        sendButton.disabled = true;
    }
}

async function loadPage() {
    const refresh = document.querySelector("#admin-messages-refresh");
    refresh.disabled = true;
    setStatus("A carregar mensagens…");
    try {
        currentUser = await apiRequest("/api/v1/auth/me/");
        if (currentUser.perfil !== "administrador") {
            const destinations = {
                colaborador: "/colaborador/",
                cliente: "/cliente/",
            };
            window.location.replace(destinations[currentUser.perfil] || "/");
            return;
        }
        const [profile, workResult] = await Promise.all([
            apiRequest("/api/v1/admin/perfil/"),
            apiRequest("/api/v1/trabalhos/"),
        ]);
        document.querySelector("#sidebar-name").textContent = profile.nome;
        document.querySelector("#sidebar-email").textContent = profile.email;
        document.querySelector("#sidebar-avatar").textContent =
            profile.nome.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toLocaleUpperCase("pt-PT");
        works = getArray(workResult);
        await loadMessages();
        setStatus("");
    } catch (error) {
        setStatus(error.message || "Não foi possível carregar as mensagens.", true);
    } finally {
        refresh.disabled = false;
    }
}

loadPage();
