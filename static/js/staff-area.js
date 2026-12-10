export function hasCapability(user, permissionCode) {
    return user.perfil === "administrador"
        || (user.perfil === "colaborador"
            && Array.isArray(user.permissoes)
            && user.permissoes.includes(permissionCode));
}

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
    document.querySelectorAll("[data-capability]").forEach((element) => {
        element.hidden = !hasCapability(user, element.dataset.capability);
    });

    const visibleLinks = [...document.querySelectorAll(".sidebar-nav .sidebar-link")]
        .filter((link) => !link.hidden);
    visibleLinks.forEach((link, index) => {
        const mark = link.querySelector(".nav-mark");
        if (mark) {
            mark.textContent = String(index + 1).padStart(2, "0");
        }
    });
}
