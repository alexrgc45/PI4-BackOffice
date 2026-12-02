export function configureStaffArea(user) {
    if (user.perfil !== "colaborador") {
        return;
    }

    document.body.classList.add("collaborator-area");
    const sidebarTitle = document.querySelector("#sidebar-title");
    const brandLink = document.querySelector(".sidebar-brand");
    const sidebarName = document.querySelector("#sidebar-name");
    const sidebarAvatar = document.querySelector("#sidebar-avatar");
    const breadcrumb = document.querySelector(".breadcrumb-muted");
    const receptionLink = document.querySelector("[data-reception-link]");
    const canAccessReception = Array.isArray(user.permissoes)
        && user.permissoes.includes("rececao_trabalhos");

    sidebarTitle.textContent = "ÁREA DO COLABORADOR";
    brandLink.href = "/colaborador/";
    brandLink.setAttribute("aria-label", "Área do colaborador");
    sidebarName.textContent = "Colaborador";
    sidebarAvatar.textContent = "CO";
    if (breadcrumb) {
        breadcrumb.textContent = "Área do colaborador";
    }

    document.querySelectorAll("[data-admin-only]").forEach((element) => {
        element.hidden = true;
    });
    if (receptionLink) {
        receptionLink.hidden = !canAccessReception;
    }

    const visibleLinks = [...document.querySelectorAll(".sidebar-nav .sidebar-link")]
        .filter((link) => !link.hidden);
    visibleLinks.forEach((link, index) => {
        const mark = link.querySelector(".nav-mark");
        if (mark) {
            mark.textContent = String(index + 1).padStart(2, "0");
        }
    });
}
