from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    AdminPasswordChangeView,
    AdminAccessListView,
    AdminProfileView,
    ClienteDetailView,
    ClienteListView,
    ColaboradorDetailView,
    CollaboratorInvitationView,
    ColaboradorListView,
    CurrentUserView,
    EncomendaRececaoListView,
    EncomendaRececaoAcceptView,
    ClientePortalProfileView,
    ClientePortalCatalogView,
    ClientePedidoCreateView,
    ClienteMensagensView,
    ClienteMensagemReadView,
    AdminMensagensView,
    AdminMensagemReadView,
    NotificacaoListView,
    NotificacaoMarkReadView,
    PermissaoColaboradorDeleteView,
    PermissaoColaboradorListCreateView,
    TemplateEtapaListCreateView,
    TemplateEtapaUpdateView,
    TokenObtainView,
    TipoTrabalhoListView,
    TrabalhoCreateView,
    TrabalhoConcluirView,
    TrabalhoConteudoClienteView,
    TrabalhoConteudoVisibilidadeView,
    TrabalhoExecucaoEtapaView,
    TrabalhoExecucaoView,
    TrabalhoRealizadosView,
    TrabalhoReabrirView,
    TrabalhoFicheiroDeleteView,
    TrabalhoFicheiroDownloadView,
    TrabalhoFicheiroUploadView,
    TrabalhoViewSet,
    UtilizadorPendenteApproveView,
    UtilizadorPendenteListView,
    UtilizadorPendenteRejectView,
)

app_name = "api"

router = DefaultRouter()
router.register("trabalhos", TrabalhoViewSet, basename="trabalho")

urlpatterns = [
    path("trabalhos/criar/", TrabalhoCreateView.as_view(), name="trabalho-criar"),
    path("trabalhos/realizados/", TrabalhoRealizadosView.as_view(), name="trabalhos-realizados"),
    path(
        "trabalhos/<int:pk>/reabrir/",
        TrabalhoReabrirView.as_view(),
        name="trabalho-reabrir",
    ),
    path(
        "trabalhos/<int:pk>/concluir/",
        TrabalhoConcluirView.as_view(),
        name="trabalho-concluir",
    ),
    path(
        "trabalhos/<int:pk>/execucao/",
        TrabalhoExecucaoView.as_view(),
        name="trabalho-execucao",
    ),
    path(
        "trabalhos/<int:pk>/partilhado/",
        TrabalhoConteudoClienteView.as_view(),
        name="trabalho-conteudo-partilhado",
    ),
    path(
        "trabalhos/<int:pk>/conteudo/<str:tipo>/<int:item_id>/visibilidade/",
        TrabalhoConteudoVisibilidadeView.as_view(),
        name="trabalho-conteudo-visibilidade",
    ),
    path(
        "trabalhos/<int:pk>/execucao/etapa/",
        TrabalhoExecucaoEtapaView.as_view(),
        name="trabalho-execucao-etapa",
    ),
    path(
        "trabalhos/<int:pk>/ficheiros/",
        TrabalhoFicheiroUploadView.as_view(),
        name="trabalho-ficheiro-upload",
    ),
    path(
        "trabalhos/<int:pk>/ficheiros/<int:file_id>/download/",
        TrabalhoFicheiroDownloadView.as_view(),
        name="trabalho-ficheiro-download",
    ),
    path(
        "trabalhos/<int:pk>/ficheiros/<int:file_id>/",
        TrabalhoFicheiroDeleteView.as_view(),
        name="trabalho-ficheiro-delete",
    ),
    path("auth/token/", TokenObtainView.as_view(), name="token-obtain"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", CurrentUserView.as_view(), name="current-user"),
    path("cliente/perfil/", ClientePortalProfileView.as_view(), name="cliente-portal-perfil"),
    path("cliente/catalogo/", ClientePortalCatalogView.as_view(), name="cliente-portal-catalogo"),
    path("cliente/pedidos/", ClientePedidoCreateView.as_view(), name="cliente-portal-pedido"),
    path("cliente/mensagens/", ClienteMensagensView.as_view(), name="cliente-portal-mensagens"),
    path(
        "cliente/mensagens/<int:pk>/ler/",
        ClienteMensagemReadView.as_view(),
        name="cliente-portal-mensagem-ler",
    ),
    path("admin/mensagens/", AdminMensagensView.as_view(), name="admin-mensagens"),
    path(
        "admin/mensagens/<int:pk>/ler/",
        AdminMensagemReadView.as_view(),
        name="admin-mensagem-ler",
    ),
    path("admin/perfil/", AdminProfileView.as_view(), name="admin-profile"),
    path(
        "admin/administradores/",
        AdminAccessListView.as_view(),
        name="admin-administradores",
    ),
    path(
        "admin/perfil/alterar-palavra-passe/",
        AdminPasswordChangeView.as_view(),
        name="admin-password-change",
    ),
    path("clientes/", ClienteListView.as_view(), name="cliente-list"),
    path(
        "clientes/<int:pk>/",
        ClienteDetailView.as_view(),
        name="cliente-detail",
    ),
    path(
        "colaboradores/<int:pk>/",
        ColaboradorDetailView.as_view(),
        name="colaborador-detail",
    ),
    path("colaboradores/", ColaboradorListView.as_view(), name="colaborador-list"),
    path(
        "convites/colaborador/",
        CollaboratorInvitationView.as_view(),
        name="convite-colaborador",
    ),
    path(
        "utilizadores/pendentes/",
        UtilizadorPendenteListView.as_view(),
        name="utilizador-pendente-list",
    ),
    path(
        "utilizadores/<int:pk>/aprovar/",
        UtilizadorPendenteApproveView.as_view(),
        name="utilizador-pendente-aprovar",
    ),
    path(
        "utilizadores/<int:pk>/rejeitar/",
        UtilizadorPendenteRejectView.as_view(),
        name="utilizador-pendente-rejeitar",
    ),
    path("notificacoes/", NotificacaoListView.as_view(), name="notificacao-list"),
    path(
        "notificacoes/<int:pk>/ler/",
        NotificacaoMarkReadView.as_view(),
        name="notificacao-marcar-lida",
    ),
    path("tipos-trabalho/", TipoTrabalhoListView.as_view(), name="tipo-trabalho-list"),
    path(
        "tipos-trabalho/<int:tipo_trabalho_id>/etapas/",
        TemplateEtapaListCreateView.as_view(),
        name="tipo-trabalho-etapas",
    ),
    path(
        "etapas-template/<int:pk>/",
        TemplateEtapaUpdateView.as_view(),
        name="template-etapa-update",
    ),
    path(
        "permissoes/colaboradores/<int:colaborador_id>/",
        PermissaoColaboradorListCreateView.as_view(),
        name="colaborador-permissoes",
    ),
    path(
        "permissoes/colaboradores/<int:colaborador_id>/<str:codigo>/",
        PermissaoColaboradorDeleteView.as_view(),
        name="colaborador-permissao-revogar",
    ),
    path("encomendas/rececao/", EncomendaRececaoListView.as_view(), name="rececao"),
    path(
        "encomendas/rececao/<int:pk>/aceitar/",
        EncomendaRececaoAcceptView.as_view(),
        name="rececao-aceitar",
    ),
] + router.urls
