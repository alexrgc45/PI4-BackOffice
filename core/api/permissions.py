from rest_framework.permissions import BasePermission

from core.models import Colaborador

from .roles import (
    ADMINISTRATOR,
    CLIENT,
    COLLABORATOR,
    get_user_role,
    user_has_permission,
)


class IsLaboratoryStaff(BasePermission):
    message = "A conta não tem permissões de equipa do laboratório."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        role = get_user_role(request.user)
        if role == ADMINISTRATOR:
            return True
        return role == COLLABORATOR and Colaborador.objects.filter(
            utilizador_id=request.user.pk,
            ativo=True,
        ).exists()


class HasLaboratoryProfile(BasePermission):
    message = "A conta não tem um perfil válido no laboratório."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and get_user_role(request.user)
        )


class IsAdministrator(BasePermission):
    message = "Esta ação só está disponível para administradores."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and get_user_role(request.user) == ADMINISTRATOR
        )


class IsClient(BasePermission):
    message = "Esta área está disponível apenas para clientes ativos."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and get_user_role(request.user) == CLIENT
            and request.user.cliente.ativo
        )


class HasDelegatedPermission(BasePermission):
    message = "Não tens permissão para aceder a esta área."

    def has_permission(self, request, view):
        permission_code = getattr(view, "permission_code", None)
        return bool(
            permission_code
            and request.user
            and request.user.is_authenticated
            and user_has_permission(request.user, permission_code)
        )
