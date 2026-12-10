import { apiRequest, clearSession } from "./api.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const clientRows = document.querySelector("#client-rows");
const searchInput = document.querySelector("#client-search");
const statusFilter = document.querySelector("#client-status");
const statusMessage = document.querySelector("#client-list-status");
const clientCount = document.querySelector("#client-count");
const refreshButton = document.querySelector("#refresh-clients");
const clientDetail = document.querySelector("#client-detail");
const clientDoctors = document.querySelector("#client-doctors");
const clientDoctorsCount = document.querySelector("#client-doctors-count");
const patientCount = document.querySelector("#client-patients-count");
const patientRows = document.querySelector("#client-patient-rows");
const patientDetail = document.querySelector("#client-patient-detail");
let clients = [];
let works = [];
let selectedClientId = null;
let selectedPatientOrderId = null;

function makeElement(tagName, className, text) {
    const element = document.createElement(tagName);
    if (className) {
        element.className = className;
    }
    if (text !== undefined) {
        element.textContent = text;
    }
    return element;
}

function initials(name) {
    return String(name || "")
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((part) => part.charAt(0))
        .join("")
        .toLocaleUpperCase("pt-PT");
}

function formatPhone(value) {
    return String(value || "").trim() || "—";
}

function formatDate(value) {
    if (!value) {
        return "Data não indicada";
    }

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return "Data não indicada";
    }

    return new Intl.DateTimeFormat("pt-PT", { dateStyle: "short" }).format(date);
}

function getClientWorks(client) {
    return works.filter((work) => String(work.cliente_id) === String(client.id));
}

function getPatients(client) {
    const cases = new Map();
    for (const work of getClientWorks(client)) {
        const orderId = String(work.encomenda);
        if (!orderId || orderId === "undefined" || orderId === "null") {
            continue;
        }

        if (!cases.has(orderId)) {
            cases.set(orderId, {
                orderId,
                nome: work.paciente_nome || "Paciente por identificar",
                idade: work.paciente_idade,
                sexo: work.paciente_sexo,
                trabalhos: [],
            });
        }
        cases.get(orderId).trabalhos.push(work);
    }

    return [...cases.values()];
}

function renderClientDetails(client) {
    if (!client) {
        clientDetail.replaceChildren(
            makeElement(
                "p",
                "client-empty-state",
                "Selecione um cliente para consultar os seus dados.",
            ),
        );
        clientDoctorsCount.textContent = "— médicos";
        clientDoctors.replaceChildren(
            makeElement(
                "p",
                "client-empty-state",
                "Selecione um cliente para ver os médicos associados.",
            ),
        );
        patientCount.textContent = "— pacientes";
        patientRows.replaceChildren(
            makeElement("li", "client-empty-state", "Selecione um cliente para ver os pacientes."),
        );
        patientDetail.replaceChildren(
            makeElement(
                "p",
                "client-empty-state",
                "Selecione um paciente para consultar os seus dados.",
            ),
        );
        return;
    }

    const doctors = Array.isArray(client.medicos_responsaveis)
        ? client.medicos_responsaveis
        : [];
    const clientWorks = getClientWorks(client);
    const header = makeElement("div", "client-detail-header");
    const identity = makeElement("div", "client-detail-identity");
    identity.append(
        makeElement(
            "span",
            `status-pill ${client.ativo ? "status-active" : "status-inactive"}`,
            client.ativo ? "ATIVO" : "INATIVO",
        ),
        makeElement("h2", "", client.nome || "Cliente"),
        makeElement(
            "p",
            "client-detail-subtitle",
            "Cliente e entidade responsável pela faturação",
        ),
    );

    const editLink = makeElement(
        "a",
        "btn btn-outline-gold client-edit-button",
        "Editar cliente",
    );
    editLink.href = `/clientes/${encodeURIComponent(String(client.id))}/editar/`;
    header.append(identity, editLink);

    const fields = [
        ["NIF", client.nif],
        ["E-mail", client.email_contacto],
        ["Telefone", formatPhone(client.telefone)],
        ["Médicos associados", doctors.join(", ")],
        ["Conta", client.tem_conta ? "Com conta" : "Sem conta"],
        ["Trabalhos", String(clientWorks.length)],
    ];
    const detailsGrid = makeElement("div", "client-detail-grid");
    for (const [label, value] of fields) {
        const field = makeElement("div", "client-detail-field");
        field.append(
            makeElement("span", "client-detail-label", label),
            makeElement("strong", "client-detail-value", value || "—"),
        );
        detailsGrid.append(field);
    }
    clientDetail.replaceChildren(header, detailsGrid);

    clientDoctorsCount.textContent =
        `${doctors.length} ${doctors.length === 1 ? "médico" : "médicos"}`;
    if (doctors.length === 0) {
        clientDoctors.replaceChildren(
            makeElement("p", "client-empty-state", "Ainda não existem médicos associados."),
        );
    } else {
        const doctorRows = doctors.map((doctor) => {
            const row = makeElement("div", "client-doctor-row");
            const avatar = makeElement("span", "client-avatar", initials(doctor));
            avatar.setAttribute("aria-hidden", "true");
            const description = makeElement("div", "client-doctor-description");
            description.append(
                makeElement("strong", "", doctor),
                makeElement("span", "", "Médico associado à clínica"),
            );
            row.append(avatar, description);
            return row;
        });
        clientDoctors.replaceChildren(...doctorRows);
    }

    renderPatients(client, getPatients(client));
}

function renderPatientDetails(client, patient) {
    if (!patient) {
        patientDetail.replaceChildren(
            makeElement(
                "p",
                "client-empty-state",
                "Selecione um paciente para consultar os seus dados.",
            ),
        );
        return;
    }

    const notice = makeElement("div", "client-patient-notice");
    notice.append(
        makeElement("span", "client-patient-lock", "♙"),
        makeElement("div", "", ""),
    );
    const noticeText = notice.lastElementChild;
    noticeText.append(
        makeElement("strong", "", "Dados fornecidos pela clínica"),
        makeElement(
            "span",
            "",
            "Informação clínica mínima registada no contexto dos trabalhos.",
        ),
    );

    const fields = [
        ["Paciente", patient.nome],
        ["Sexo / idade", [patient.sexo, patient.idade !== null && patient.idade !== undefined
            ? `${patient.idade} anos`
            : null]
            .filter(Boolean)
            .join(" · ") || "—"],
        ["Clínica", client.nome],
    ];
    const details = makeElement("div", "client-patient-data-grid");
    for (const [label, value] of fields) {
        const field = makeElement("div", "client-detail-field");
        field.append(
            makeElement("span", "client-detail-label", label),
            makeElement("strong", "client-detail-value", value || "—"),
        );
        details.append(field);
    }

    const worksHeading = makeElement("div", "client-patient-works-heading");
    worksHeading.append(
        makeElement("h3", "", "Trabalhos desta clínica"),
        makeElement(
            "span",
            "panel-count",
            `${patient.trabalhos.length} ${patient.trabalhos.length === 1 ? "trabalho" : "trabalhos"}`,
        ),
    );

    const workList = makeElement("ul", "client-patient-work-list");
    for (const work of patient.trabalhos) {
        const row = makeElement("li", "client-patient-work-row");
        const description = makeElement("div", "client-patient-work-description");
        description.append(
            makeElement("strong", "", work.tipo_trabalho_nome || work.natureza || "Trabalho"),
            makeElement(
                "span",
                "",
                `#${work.id} · ${formatDate(work.criado_em)}`,
            ),
        );
        const state = String(work.estado || "Por indicar");
        const stateClass = state.toLocaleLowerCase("pt-PT").includes("conclu")
            ? "status-complete"
            : "client-work-status";
        row.append(
            description,
            makeElement("span", `status-pill ${stateClass}`, state.toLocaleUpperCase("pt-PT")),
        );
        workList.append(row);
    }

    patientDetail.replaceChildren(notice, details, worksHeading, workList);
}

function renderPatients(client, patients) {
    patientCount.textContent =
        `${patients.length} ${patients.length === 1 ? "paciente" : "pacientes"}`;
    patientRows.replaceChildren();

    if (patients.length === 0) {
        selectedPatientOrderId = null;
        patientRows.append(
            makeElement(
                "li",
                "client-empty-state",
                "Ainda não existem pacientes associados a trabalhos desta clínica.",
            ),
        );
        renderPatientDetails(client, null);
        return;
    }

    if (!patients.some((patient) => patient.orderId === String(selectedPatientOrderId))) {
        selectedPatientOrderId = patients[0].orderId;
    }

    for (const patient of patients) {
        const item = makeElement("li", "client-patient-entry");
        const button = makeElement("button", "client-patient-button");
        button.type = "button";
        button.setAttribute(
            "aria-pressed",
            String(patient.orderId === String(selectedPatientOrderId)),
        );
        button.addEventListener("click", () => {
            selectedPatientOrderId = patient.orderId;
            renderPatients(client, patients);
        });

        const avatar = makeElement("span", "client-avatar", initials(patient.nome));
        avatar.setAttribute("aria-hidden", "true");
        const summary = makeElement("span", "client-registry-summary");
        summary.append(
            makeElement("strong", "", patient.nome),
            makeElement(
                "span",
                "",
                `${patient.trabalhos.length} ${patient.trabalhos.length === 1 ? "trabalho" : "trabalhos"}`,
            ),
        );
        const chevron = makeElement("span", "client-registry-chevron", "›");
        chevron.setAttribute("aria-hidden", "true");
        button.append(avatar, summary, chevron);
        item.append(button);
        patientRows.append(item);
    }

    const selectedPatient = patients.find(
        (patient) => patient.orderId === String(selectedPatientOrderId),
    );
    renderPatientDetails(client, selectedPatient);
}

function renderClients() {
    const searchTerm = searchInput.value.trim().toLocaleLowerCase("pt-PT");
    const selectedStatus = statusFilter.value;
    const filteredClients = clients.filter((client) => {
        const doctors = Array.isArray(client.medicos_responsaveis)
            ? client.medicos_responsaveis
            : [];
        const searchableText = [
            client.id,
            client.nome,
            client.nif,
            client.email_contacto,
            client.telefone,
            ...doctors,
        ].filter(Boolean).join(" ").toLocaleLowerCase("pt-PT");
        const matchesStatus = !selectedStatus
            || (selectedStatus === "active" && client.ativo)
            || (selectedStatus === "inactive" && !client.ativo);

        return (!searchTerm || searchableText.includes(searchTerm)) && matchesStatus;
    });

    clientCount.textContent =
        `${filteredClients.length} ${filteredClients.length === 1 ? "entidade responsável" : "entidades responsáveis"}`;
    clientRows.replaceChildren();

    if (filteredClients.length === 0) {
        clientRows.append(
            makeElement(
                "li",
                "client-empty-state",
                clients.length === 0
                    ? "Ainda não existem clientes registados."
                    : "Nenhum cliente corresponde aos filtros selecionados.",
            ),
        );
        selectedClientId = null;
        renderClientDetails(null);
        return;
    }

    if (!filteredClients.some((client) => String(client.id) === String(selectedClientId))) {
        selectedClientId = filteredClients[0].id;
        selectedPatientOrderId = null;
    }

    for (const client of filteredClients) {
        const listItem = makeElement("li", "client-registry-entry");
        const button = makeElement("button", "client-registry-item");
        button.type = "button";
        button.setAttribute(
            "aria-pressed",
            String(String(client.id) === String(selectedClientId)),
        );
        button.addEventListener("click", () => {
            selectedClientId = client.id;
            selectedPatientOrderId = null;
            renderClients();
        });

        const avatar = makeElement("span", "client-avatar", initials(client.nome));
        avatar.setAttribute("aria-hidden", "true");
        const clientPatients = getPatients(client);
        const summary = makeElement("span", "client-registry-summary");
        summary.append(
            makeElement("strong", "", client.nome || "Cliente"),
            makeElement(
                "span",
                "",
                `${clientPatients.length} ${clientPatients.length === 1 ? "paciente" : "pacientes"}`,
            ),
        );
        const chevron = makeElement("span", "client-registry-chevron", "›");
        chevron.setAttribute("aria-hidden", "true");
        button.append(avatar, summary, chevron);
        listItem.append(button);
        clientRows.append(listItem);
    }

    const selectedClient = filteredClients.find(
        (client) => String(client.id) === String(selectedClientId),
    );
    renderClientDetails(selectedClient);
}

async function loadClients() {
    refreshButton.disabled = true;
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A carregar clientes e trabalhos…";

    try {
        const [user, clientResult, workResult] = await Promise.all([
            apiRequest("/api/v1/auth/me/"),
            apiRequest("/api/v1/clientes/"),
            apiRequest("/api/v1/trabalhos/"),
        ]);
        if (!hasCapability(user, "gerir_clientes")) {
            clearSession();
            window.location.replace("/");
            return;
        }
        configureStaffArea(user);
        if (!Array.isArray(clientResult) || !Array.isArray(workResult)) {
            throw new Error("A resposta do servidor não contém listas válidas de clientes e trabalhos.");
        }

        document.querySelector("#sidebar-email").textContent = user.email;
        clients = clientResult;
        works = workResult;
        selectedClientId = null;
        selectedPatientOrderId = null;
        renderClients();
        statusMessage.textContent = `${clients.length} ${clients.length === 1 ? "cliente carregado." : "clientes carregados."}`;
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível carregar os clientes.";
        statusMessage.classList.add("dashboard-status-error");
        clientCount.textContent = "— entidades responsáveis";
        clientRows.replaceChildren();
        renderClientDetails(null);
    } finally {
        refreshButton.disabled = false;
    }
}

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

searchInput.addEventListener("input", renderClients);
statusFilter.addEventListener("change", renderClients);
refreshButton.addEventListener("click", loadClients);

loadClients();
