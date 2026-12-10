import { apiRequest, clearSession } from "./api.js";
import { configureStaffArea, hasCapability } from "./staff-area.js?v=20261210-0001";

const form = document.querySelector("#create-work-form");
const clientSelect = document.querySelector("#client-select");
const doctorSelect = document.querySelector("#doctor-select");
const statusMessage = document.querySelector("#create-work-status");
const submitButton = document.querySelector("#submit-create");
const toothInput = document.querySelector("#tooth-numbers");
const odontogram = document.querySelector("#odontogram");
const workTypeInput = document.querySelector("#work-type");
const workTypeOptions = document.querySelector("#work-type-tabs");
const workTypeCustom = document.querySelector("#work-type-custom");
const materialCustom = document.querySelector("#material-custom");
const selectedMaterials = document.querySelector("#selected-materials");
const materials = new Set();

document.querySelector("#logout-button").addEventListener("click", () => {
    clearSession();
    window.location.replace("/");
});

document.querySelector("#cancel-create").addEventListener("click", () => {
    window.location.assign("/trabalhos/");
});

const defaultDeadline = new Date();
defaultDeadline.setDate(defaultDeadline.getDate() + 7);
document.querySelector("#deadline").value = defaultDeadline.toISOString().slice(0, 10);

function buildOdontogram() {
    const upper = [18,17,16,15,14,13,12,11,21,22,23,24,25,26,27,28];
    const lower = [48,47,46,45,44,43,42,41,31,32,33,34,35,36,37,38];
    const selected = new Set();

    for (const rowNumbers of [upper, lower]) {
        const row = document.createElement("div");
        row.className = "odontogram-row";
        for (const number of rowNumbers) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "tooth";
            button.dataset.tooth = String(number);
            button.setAttribute("aria-label", `Dente ${number}`);
            button.title = `Dente ${number}`;
            button.innerHTML = `<span class="tooth-number">${number}</span><span class="tooth-shape" aria-hidden="true"></span>`;
            button.addEventListener("click", () => {
                if (selected.has(number)) {
                    selected.delete(number);
                    button.classList.remove("selected");
                } else {
                    selected.add(number);
                    button.classList.add("selected");
                }
                toothInput.value = [...selected].sort((a, b) => a - b).join(",");
            });
            row.append(button);
        }
        odontogram.append(row);
    }

    document.querySelector("#odontogram-clear").addEventListener("click", () => {
        selected.clear();
        odontogram.querySelectorAll(".tooth.selected").forEach((button) => {
            button.classList.remove("selected");
        });
        toothInput.value = "";
    });
}

buildOdontogram();

function selectWorkType(name) {
    workTypeInput.value = name;
    workTypeOptions.querySelectorAll("[data-type]").forEach((button) => {
        button.classList.toggle("selected", button.dataset.type === name);
        button.setAttribute("aria-pressed", String(button.dataset.type === name));
    });
}

function addWorkTypeOption(name) {
    const existing = [...workTypeOptions.querySelectorAll("[data-type]")]
        .find((button) => button.dataset.type.toLocaleLowerCase("pt-PT") === name.toLocaleLowerCase("pt-PT"));
    if (existing) {
        selectWorkType(existing.dataset.type);
        return;
    }

    const button = document.createElement("button");
    button.type = "button";
    button.dataset.type = name;
    button.textContent = name;
    workTypeOptions.append(button);
    selectWorkType(name);
}

function renderMaterials() {
    selectedMaterials.replaceChildren();
    for (const name of materials) {
        const chip = document.createElement("span");
        chip.className = "selected-item";
        const label = document.createElement("span");
        label.textContent = name;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.setAttribute("aria-label", `Remover ${name}`);
        remove.textContent = "×";
        remove.addEventListener("click", () => {
            materials.delete(name);
            renderMaterials();
        });
        chip.append(label, remove);
        selectedMaterials.append(chip);
    }
}

function addMaterial() {
    const name = materialCustom.value.trim();
    if (!name) return;
    materials.add(name);
    materialCustom.value = "";
    renderMaterials();
}

workTypeOptions.addEventListener("click", (event) => {
    const button = event.target.closest("[data-type]");
    if (button) selectWorkType(button.dataset.type);
});

document.querySelector("#add-work-type").addEventListener("click", () => {
    const name = workTypeCustom.value.trim();
    if (!name) {
        workTypeCustom.focus();
        return;
    }
    addWorkTypeOption(name);
    workTypeCustom.value = "";
});

workTypeCustom.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        document.querySelector("#add-work-type").click();
    }
});

document.querySelector("#nature-toggle").addEventListener("click", (event) => {
    const button = event.target.closest("[data-nature]");
    if (!button) return;
    document.querySelector("#nature").value = button.dataset.nature;
    document.querySelectorAll("#nature-toggle [data-nature]").forEach((option) => {
        option.classList.toggle("selected", option === button);
        option.setAttribute("aria-pressed", String(option === button));
    });
});

document.querySelector("#add-material").addEventListener("click", addMaterial);
materialCustom.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        addMaterial();
    }
});

async function loadOptions() {
    try {
        const [user, clients, collaborators, types] = await Promise.all([
            apiRequest("/api/v1/auth/me/"),
            apiRequest("/api/v1/clientes/"),
            apiRequest("/api/v1/colaboradores/"),
            apiRequest("/api/v1/tipos-trabalho/"),
        ]);
        if (!hasCapability(user, "criar_trabalhos")) {
            clearSession();
            window.location.replace("/");
            return;
        }

        configureStaffArea(user);
        document.querySelector("#sidebar-email").textContent = user.email;
        clientSelect.replaceChildren();
        clientSelect.append(new Option("Selecionar cliente", ""));
        for (const client of clients) {
            clientSelect.append(new Option(client.nome, String(client.id)));
        }
        if (clientSelect.options.length === 2) {
            clientSelect.selectedIndex = 1;
        }

        doctorSelect.replaceChildren();
        doctorSelect.append(new Option("Selecionar médico", ""));
        for (const collaborator of collaborators) {
            doctorSelect.append(new Option(collaborator.nome, String(collaborator.id)));
        }
        for (const type of types.filter((item) => item.ativo)) {
            addWorkTypeOption(type.nome);
        }
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível carregar os dados.";
        statusMessage.classList.add("dashboard-status-error");
    }
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submitButton.disabled = true;
    statusMessage.classList.remove("dashboard-status-error");
    statusMessage.textContent = "A criar trabalho…";

    const toothNumbers = toothInput.value
        .split(",")
        .map((value) => Number.parseInt(value.trim(), 10))
        .filter((value) => Number.isInteger(value));
    const shade = document.querySelector("#shade").value.trim();
    const notes = document.querySelector("#notes").value.trim();

    try {
        const result = await apiRequest("/api/v1/trabalhos/criar/", {
            method: "POST",
            body: {
                client_id: clientSelect.value ? Number(clientSelect.value) : null,
                doctor_id: doctorSelect.value ? Number(doctorSelect.value) : null,
                patient_name: document.querySelector("#patient-name").value.trim() || "Paciente por identificar",
                patient_age: document.querySelector("#patient-age").value
                    ? Number(document.querySelector("#patient-age").value)
                    : null,
                work_type: workTypeInput.value.trim() || "Não especificado",
                nature: document.querySelector("#nature").value || "Não especificada",
                materials: [...materials],
                shade,
                notes,
                deadline: document.querySelector("#deadline").value || null,
                consultation_date: document.querySelector("#consultation-date").value || null,
                priority: document.querySelector("#priority").value,
                patient_sex: document.querySelector("#patient-sex").value || null,
                tooth_numbers: toothNumbers,
            },
        });

        statusMessage.textContent = result.warnings?.length
            ? `Trabalho #${result.id} criado. ${result.warnings.join(" ")}`
            : `Trabalho #${result.id} criado com sucesso.`;
        window.setTimeout(() => window.location.assign("/trabalhos/"), result.warnings?.length ? 2500 : 700);
    } catch (error) {
        statusMessage.textContent = error.message || "Não foi possível criar o trabalho.";
        statusMessage.classList.add("dashboard-status-error");
    } finally {
        submitButton.disabled = false;
    }
});

loadOptions();
