import { apiRequest } from "./api.js";

const form = document.querySelector("#invitation-form");
const intro = document.querySelector("#invitation-intro");
const passwordInput = document.querySelector("#invitation-password");
const confirmPasswordInput = document.querySelector("#invitation-confirm-password");
const submitButton = document.querySelector("#invitation-submit");
const statusMessage = document.querySelector("#invitation-status");
const errorMessage = document.querySelector("#invitation-error");
const loginLink = document.querySelector("#invitation-login-link");
const token = new URLSearchParams(window.location.search).get("token");

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.hidden = !message;
}

if (!token) {
    intro.textContent = "Este link de convite não é válido.";
    showError("Abra o link de convite completo que recebeu do administrador.");
} else {
    try {
        const invitation = await apiRequest(
            `/api/v1/convites/colaborador/?token=${encodeURIComponent(token)}`,
        );
        intro.textContent = `Convite para ${invitation.nome} (${invitation.email}).`;
        form.hidden = false;
        submitButton.disabled = false;
    } catch (error) {
        intro.textContent = "Não foi possível validar o convite.";
        showError(error.message || "O convite é inválido, expirou ou já foi utilizado.");
    }
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showError("");
    if (!form.reportValidity()) {
        return;
    }
    if (passwordInput.value !== confirmPasswordInput.value) {
        showError("A confirmação da palavra-passe não coincide.");
        confirmPasswordInput.focus();
        return;
    }

    submitButton.disabled = true;
    statusMessage.textContent = "A guardar palavra-passe…";
    statusMessage.hidden = false;

    try {
        await apiRequest("/api/v1/convites/colaborador/", {
            method: "POST",
            body: {
                token,
                password: passwordInput.value,
                confirm_password: confirmPasswordInput.value,
            },
        });
        form.hidden = true;
        statusMessage.textContent = "";
        statusMessage.hidden = true;
        intro.textContent = "A palavra-passe foi definida. Já pode iniciar sessão.";
        loginLink.hidden = false;
        window.history.replaceState(null, "", window.location.pathname);
    } catch (error) {
        showError(error.message || "Não foi possível definir a palavra-passe.");
        submitButton.disabled = false;
    } finally {
        passwordInput.value = "";
        confirmPasswordInput.value = "";
    }
});
