import hashlib
from datetime import datetime, timedelta, timezone as datetime_timezone
from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.hashers import check_password, make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.files.storage import default_storage
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from .models import (
    Administrador,
    Auditoria,
    Cliente,
    Colaborador,
    Convite,
    EtapaTrabalho,
    Encomenda,
    Ficheiro,
    Material,
    Mensagem,
    MedicoResponsavel,
    Notificacao,
    Nota,
    PermissaoColaborador,
    RegistoUtilizador,
    RegistoEtapa,
    TentativaLogin,
    TemplateEtapa,
    TipoTrabalho,
    Trabalho,
    TrabalhoDente,
    TrabalhoMaterial,
    Utilizador,
)


class DashboardTests(TestCase):
    def test_welcome_page_loads(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bem-vindo ao")
        self.assertContains(response, 'href="/login/"')
        self.assertContains(response, 'id="theme-toggle"')

    def test_login_page_loads(self):
        response = self.client.get("/login/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bem-vindo de volta")
        self.assertContains(response, "/static/js/theme.js")

    def test_role_portal_pages_load(self):
        collaborator_response = self.client.get("/colaborador/")
        client_response = self.client.get("/cliente/")
        messages_response = self.client.get("/mensagens/")

        self.assertEqual(collaborator_response.status_code, 200)
        self.assertContains(collaborator_response, "Execução e etapas")
        self.assertContains(collaborator_response, "/static/js/collaborator-portal.js")
        self.assertEqual(client_response.status_code, 200)
        self.assertContains(client_response, "Dados de Faturação")
        self.assertContains(client_response, "/static/js/client-portal.js")
        self.assertEqual(
            client_response.content.count(b'data-client-view-button="new-order"'),
            2,
        )
        self.assertContains(client_response, 'id="client-order-type-tabs"')
        self.assertContains(client_response, 'id="client-order-odontogram"')
        self.assertContains(client_response, "Mensagens")
        self.assertEqual(messages_response.status_code, 404)

    def test_dashboard_loads(self):
        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Visão geral")
        self.assertContains(response, "/static/js/admin-dashboard.js")
        self.assertContains(response, 'href="/notificacoes/"')
        self.assertNotContains(response, 'href="/mensagens/"')

    def test_admin_work_list_loads(self):
        response = self.client.get("/trabalhos/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Todos os trabalhos")
        self.assertContains(response, "/static/js/admin-work-list.js")

    def test_admin_work_detail_page_loads(self):
        response = self.client.get("/trabalhos/123/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Resumo do trabalho")
        self.assertContains(response, "/static/js/admin-work-detail.js")
        self.assertContains(response, "Execução")
        self.assertContains(response, 'id="work-tab-data"')
        self.assertContains(response, 'aria-controls="work-panel-data"')
        self.assertContains(response, 'id="execution-complete-work-button"')
        self.assertContains(response, 'id="work-tab-items"')
        self.assertContains(response, 'id="work-panel-items"')
        self.assertContains(response, 'id="work-items-list"')
        self.assertContains(response, 'id="work-materials-list"')
        self.assertContains(response, 'id="work-tab-odontogram"')
        self.assertContains(response, 'id="work-panel-odontogram"')
        self.assertContains(response, 'id="work-odontogram-upper"')
        self.assertContains(response, 'id="work-odontogram-lower"')
        self.assertContains(response, 'id="work-tab-stages"')
        self.assertContains(response, 'id="work-panel-stages"')
        self.assertContains(response, 'id="work-stages-list"')
        self.assertContains(response, 'id="work-tab-content"')
        self.assertContains(response, 'id="work-panel-content"')
        self.assertContains(response, 'id="work-content-list"')
        self.assertContains(response, 'id="work-content-share"')
        self.assertContains(response, 'id="work-tab-history"')
        self.assertContains(response, 'id="work-panel-history"')
        self.assertContains(response, 'id="work-history-list"')
        self.assertContains(response, "Paciente e entidade responsável")
        self.assertContains(response, 'id="work-data-demographics"')
        self.assertEqual(response.content.decode().count('class="work-data-field"'), 6)
        self.assertContains(response, 'id="work-data-consultation"')
        self.assertContains(response, "Notas de execução")
        self.assertContains(response, "Odontograma")
        self.assertContains(response, "Por definir")
        self.assertContains(response, 'id="execution-start-stage-button"')
        self.assertContains(response, 'id="execution-start-stage"')
        self.assertContains(response, 'id="execution-start-collaborator"')

    def test_admin_reception_page_loads(self):
        response = self.client.get("/rececao-trabalhos/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Receção de trabalhos")
        self.assertContains(response, "/static/js/admin-reception.js")
        self.assertContains(response, 'href="/rececao-trabalhos/"')

    def test_admin_work_history_page_loads(self):
        response = self.client.get("/historico/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Histórico")
        self.assertContains(response, "/static/js/admin-work-history.js")

    def test_admin_client_page_loads(self):
        response = self.client.get("/clientes/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Clientes")
        self.assertContains(response, "/static/js/admin-client-list.js")

    def test_admin_collaborator_page_loads(self):
        response = self.client.get("/colaboradores/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Colaboradores")
        self.assertContains(response, "/static/js/admin-collaborator-list.js")
        self.assertContains(response, 'id="new-collaborator-button"')
        self.assertContains(response, 'id="collaborator-edit-modal"')
        self.assertContains(response, 'id="collaborator-create-modal"')
        self.assertContains(response, "Telemóvel *")
        self.assertContains(response, "Guardar colaborador")
        self.assertContains(response, 'href="/permissoes/"')

    def test_collaborator_invitation_page_loads(self):
        response = self.client.get("/convite/colaborador/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Definir palavra-passe")
        self.assertContains(response, "/static/js/collaborator-invitation.js")

    def test_admin_pending_user_page_loads(self):
        response = self.client.get("/aceitar-utilizadores/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aceitar utilizadores")
        self.assertContains(response, "/static/js/admin-pending-users.js")

    def test_admin_notification_page_loads(self):
        response = self.client.get("/notificacoes/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Notificações")
        self.assertContains(response, "/static/js/admin-notifications.js")

    def test_admin_permissions_page_loads(self):
        response = self.client.get("/permissoes/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Permissões")
        self.assertContains(response, "Receção de trabalhos")
        self.assertContains(response, "/static/js/admin-permissions.js")

    def test_admin_stage_configuration_page_loads(self):
        response = self.client.get("/configuracao-etapas/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Configuração de etapas")
        self.assertContains(response, 'class="stage-workspace-heading"')
        self.assertContains(response, "stage-refresh-button")
        self.assertContains(response, 'aria-controls="stage-create-form"')
        self.assertContains(response, "/static/js/admin-stage-configuration.js")

    def test_admin_profile_page_loads(self):
        response = self.client.get("/perfil/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Informações da conta")
        self.assertContains(response, "Alterar palavra-passe")
        self.assertContains(response, "/static/js/admin-profile.js")


class ApiAuthenticationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_cors_preflight_allows_flutter_web_origin(self):
        response = self.client.options(
            "/api/v1/auth/token/",
            HTTP_ORIGIN="http://127.0.0.1:7357",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["access-control-allow-origin"],
            "http://127.0.0.1:7357",
        )

        authenticated_response = self.client.options(
            "/api/v1/auth/me/",
            HTTP_ORIGIN="http://127.0.0.1:7357",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization",
        )

        self.assertEqual(authenticated_response.status_code, 200)
        self.assertIn(
            "authorization",
            authenticated_response["access-control-allow-headers"].lower(),
        )

    def test_profile_requires_authentication(self):
        response = self.client.get("/api/v1/auth/me/")

        self.assertEqual(response.status_code, 401)

    @patch("core.api.serializers.Utilizador.objects.get")
    def test_token_login_returns_jwt_for_active_user(self, get_user):
        user = Utilizador(
            id=1,
            email="teste@example.com",
            password_hash=make_password("password-123"),
            ativo=True,
            criado_em=datetime.now(datetime_timezone.utc),
            atualizado_em=datetime.now(datetime_timezone.utc),
        )
        get_user.return_value = user

        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": "teste@example.com", "password": "password-123"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    @patch("core.api.serializers.Utilizador.objects.get")
    def test_token_login_rejects_invalid_password(self, get_user):
        get_user.return_value = Utilizador(
            id=1,
            email="teste@example.com",
            password_hash=make_password("different-password"),
            ativo=True,
            criado_em=datetime.now(datetime_timezone.utc),
            atualizado_em=datetime.now(datetime_timezone.utc),
        )

        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": "teste@example.com", "password": "wrong-password"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    @patch(
        "core.api.serializers.get_user_permissions",
        return_value=["rececao_trabalhos"],
    )
    @patch("core.api.serializers.get_user_role", return_value="administrador")
    @patch("core.api.authentication.Utilizador.objects.get")
    def test_profile_returns_authenticated_user(
        self,
        get_user,
        get_role,
        get_permissions,
    ):
        user = Utilizador(
            id=1,
            email="teste@example.com",
            password_hash=make_password("password-123"),
            ativo=True,
            criado_em=datetime.now(datetime_timezone.utc),
            atualizado_em=datetime.now(datetime_timezone.utc),
        )
        get_user.return_value = user
        token = self.client.post(
            "/api/v1/auth/token/",
            {"email": "teste@example.com", "password": "password-123"},
            format="json",
        )

        get_user.return_value = user
        response = self.client.get(
            "/api/v1/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {token.data['access']}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "teste@example.com")
        self.assertEqual(response.data["perfil"], "administrador")
        self.assertEqual(response.data["permissoes"], ["rececao_trabalhos"])


class WorkAccessApiTests(TransactionTestCase):
    schema_models = (
        Utilizador,
        Administrador,
        Colaborador,
        Cliente,
        Convite,
        RegistoUtilizador,
        TentativaLogin,
        TipoTrabalho,
        TemplateEtapa,
        Encomenda,
        Trabalho,
        TrabalhoDente,
        Material,
        TrabalhoMaterial,
        EtapaTrabalho,
        RegistoEtapa,
        Ficheiro,
        Nota,
        Mensagem,
        Auditoria,
        Notificacao,
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with connection.schema_editor() as schema_editor:
            for model in cls.schema_models:
                schema_editor.create_model(model)

    @classmethod
    def tearDownClass(cls):
        with connection.schema_editor() as schema_editor:
            for model in reversed(cls.schema_models):
                schema_editor.delete_model(model)
        super().tearDownClass()

    def setUp(self):
        Notificacao.objects.all().delete()
        Ficheiro.objects.all().delete()
        Auditoria.objects.all().delete()
        Mensagem.objects.all().delete()
        Nota.objects.all().delete()
        RegistoEtapa.objects.all().delete()
        EtapaTrabalho.objects.all().delete()
        TemplateEtapa.objects.all().delete()
        TentativaLogin.objects.all().delete()
        RegistoUtilizador.objects.all().delete()
        Convite.objects.all().delete()
        PermissaoColaborador.objects.all().delete()
        TrabalhoMaterial.objects.all().delete()
        TrabalhoDente.objects.all().delete()
        Trabalho.objects.all().delete()
        Encomenda.objects.all().delete()
        Material.objects.all().delete()
        Cliente.objects.all().delete()
        Colaborador.objects.all().delete()
        Administrador.objects.all().delete()
        TipoTrabalho.objects.all().delete()
        Utilizador.objects.all().delete()

        self.api = APIClient()
        self.admin = self.create_user("admin@example.com")
        Administrador.objects.create(utilizador=self.admin, nome="Admin")
        self.collaborator = self.create_user("tecnico@example.com")
        Colaborador.objects.create(
            utilizador=self.collaborator,
            nome="Técnico",
            ativo=True,
        )
        self.client_one = self.create_client("cliente1@example.com", "111111111")
        self.client_two = self.create_client("cliente2@example.com", "222222222")
        self.work_type = TipoTrabalho.objects.create(nome="Coroa", ativo=True)

        self.client_work = self.create_work(self.client_one, "Por Iniciar")
        self.other_client_work = self.create_work(self.client_two, "Por Iniciar")
        self.completed_work = self.create_work(self.client_one, "Concluído")
        self.review_work = self.create_work(self.client_one, "pendente")
        self.pending_order = Encomenda.objects.create(
            cliente=self.client_one,
            criada_por=self.admin,
            paciente_nome="Novo pedido",
            estado="pendente",
            data_criacao=django_timezone.now(),
        )

    def create_user(self, email, active=True):
        now = django_timezone.now()
        return Utilizador.objects.create(
            email=email,
            password_hash=make_password("test-password"),
            ativo=active,
            criado_em=now,
            atualizado_em=now,
        )

    def create_client(self, email, nif):
        user = self.create_user(email)
        return Cliente.objects.create(
            utilizador=user,
            nome=email,
            nif=nif,
            tem_conta=True,
            ativo=True,
        )

    def create_pending_client(self, email, nif):
        user = self.create_user(email, active=False)
        client = Cliente.objects.create(
            utilizador=user,
            nome=email,
            nif=nif,
            tem_conta=True,
            ativo=False,
        )
        return user, client

    def create_pending_collaborator(self, email):
        user = self.create_user(email, active=False)
        collaborator = Colaborador.objects.create(
            utilizador=user,
            nome="Colaborador Pendente",
            ativo=False,
        )
        return user, collaborator

    def create_notification(self, user, title, created_at=None):
        return Notificacao.objects.create(
            utilizador=user,
            tipo="trabalho_atualizado",
            titulo=title,
            conteudo="Atualização de demonstração.",
            criada_em=created_at or django_timezone.now(),
        )

    def create_template_stage(self, name, order, active=True):
        return TemplateEtapa.objects.create(
            tipo_trabalho=self.work_type,
            nome_etapa=name,
            ordem=order,
            ativa=active,
        )

    def create_work_stage(
        self,
        work,
        template,
        name,
        order,
        state="Por Iniciar",
        active=True,
    ):
        now = django_timezone.now()
        return EtapaTrabalho.objects.create(
            trabalho=work,
            template_etapa=template,
            nome=name,
            ordem=order,
            estado=state,
            ativa=active,
            criada_em=now,
            atualizada_em=now,
        )

    def test_seed_default_stages_populates_only_unconfigured_types_idempotently(self):
        configured_type = TipoTrabalho.objects.create(
            nome="Prótese parcial",
            ativo=True,
        )
        existing_stage = TemplateEtapa.objects.create(
            tipo_trabalho=configured_type,
            nome_etapa="Etapa personalizada",
            ordem=1,
            ativa=True,
        )

        call_command("seed_default_stages", stdout=StringIO())
        first_seed_count = TemplateEtapa.objects.filter(
            tipo_trabalho=self.work_type
        ).count()
        call_command("seed_default_stages", stdout=StringIO())

        self.assertEqual(first_seed_count, 7)
        self.assertEqual(
            TemplateEtapa.objects.filter(tipo_trabalho=self.work_type).count(),
            first_seed_count,
        )
        self.assertEqual(
            TemplateEtapa.objects.filter(tipo_trabalho=configured_type).count(),
            1,
        )
        existing_stage.refresh_from_db()
        self.assertEqual(existing_stage.nome_etapa, "Etapa personalizada")

    def create_work(self, client, state):
        now = django_timezone.now()
        order = Encomenda.objects.create(
            cliente=client,
            criada_por=self.admin,
            paciente_nome=f"Paciente {client.pk} {state}",
            estado="aceite",
            data_criacao=now,
        )
        return Trabalho.objects.create(
            encomenda=order,
            tipo_trabalho=self.work_type,
            natureza="Prótese fixa",
            estado=state,
            criado_em=now,
            atualizado_em=now,
        )

    def test_administrator_can_view_and_update_profile(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/admin/perfil/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["nome"], "Admin")
        self.assertEqual(response.data["email"], "admin@example.com")
        self.assertTrue(response.data["ativo"])

        response = self.api.patch(
            "/api/v1/admin/perfil/",
            {"nome": "Administradora", "email": "novo-admin@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["nome"], "Administradora")
        self.assertEqual(response.data["email"], "novo-admin@example.com")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, "novo-admin@example.com")
        self.assertEqual(self.admin.administrador.nome, "Administradora")

    def test_administrator_profile_rejects_an_email_in_use(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.patch(
            "/api/v1/admin/perfil/",
            {"email": self.collaborator.email},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, "admin@example.com")

    def test_administrator_can_change_password(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            "/api/v1/admin/perfil/alterar-palavra-passe/",
            {
                "current_password": "test-password",
                "new_password": "new-password-123",
                "confirm_password": "new-password-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(check_password("new-password-123", self.admin.password_hash))

    def test_password_change_rejects_wrong_current_password_or_confirmation(self):
        self.api.force_authenticate(user=self.admin)

        wrong_current_response = self.api.post(
            "/api/v1/admin/perfil/alterar-palavra-passe/",
            {
                "current_password": "wrong-password",
                "new_password": "new-password-123",
                "confirm_password": "new-password-123",
            },
            format="json",
        )
        mismatch_response = self.api.post(
            "/api/v1/admin/perfil/alterar-palavra-passe/",
            {
                "current_password": "test-password",
                "new_password": "new-password-123",
                "confirm_password": "different-password",
            },
            format="json",
        )
        short_password_response = self.api.post(
            "/api/v1/admin/perfil/alterar-palavra-passe/",
            {
                "current_password": "test-password",
                "new_password": "short",
                "confirm_password": "short",
            },
            format="json",
        )

        self.assertEqual(wrong_current_response.status_code, 400)
        self.assertEqual(mismatch_response.status_code, 400)
        self.assertEqual(short_password_response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(check_password("test-password", self.admin.password_hash))

    def test_only_administrators_can_manage_admin_profile(self):
        self.api.force_authenticate(user=self.collaborator)

        profile_response = self.api.get("/api/v1/admin/perfil/")
        password_response = self.api.post(
            "/api/v1/admin/perfil/alterar-palavra-passe/",
            {},
            format="json",
        )

        self.assertEqual(profile_response.status_code, 403)
        self.assertEqual(password_response.status_code, 403)

    def test_client_only_sees_works_for_own_clinic(self):
        self.api.force_authenticate(user=self.client_one.utilizador)

        response = self.api.get("/api/v1/trabalhos/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in response.data},
            {
                self.client_work.pk,
                self.completed_work.pk,
                self.review_work.pk,
            },
        )

    def test_client_cannot_retrieve_another_clinics_work(self):
        self.api.force_authenticate(user=self.client_one.utilizador)

        response = self.api.get(
            f"/api/v1/trabalhos/{self.other_client_work.pk}/"
        )

        self.assertEqual(response.status_code, 404)

    def test_collaborator_sees_operational_works_but_not_history_or_review(self):
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.get("/api/v1/trabalhos/")

        self.assertEqual(response.status_code, 200)
        visible_ids = {item["id"] for item in response.data}
        self.assertEqual(
            visible_ids,
            {self.client_work.pk, self.other_client_work.pk},
        )

    def test_administrator_sees_all_works(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/trabalhos/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 4)
        client_ids_by_name = {
            item["cliente_nome"]: item["cliente_id"]
            for item in response.data
        }
        self.assertEqual(
            client_ids_by_name[self.client_one.nome],
            self.client_one.pk,
        )
        self.assertEqual(
            client_ids_by_name[self.client_two.nome],
            self.client_two.pk,
        )

    def test_work_detail_includes_saved_teeth_and_materials(self):
        material = Material.objects.create(
            nome="Dissilicato de lítio",
            ativo=True,
        )
        TrabalhoMaterial.objects.create(
            trabalho=self.client_work,
            material=material,
        )
        TrabalhoDente.objects.create(trabalho=self.client_work, numero_dente=21)
        TrabalhoDente.objects.create(trabalho=self.client_work, numero_dente=11)
        self.api.force_authenticate(user=self.admin)

        response = self.api.get(f"/api/v1/trabalhos/{self.client_work.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["dentes"], [11, 21])
        self.assertEqual(response.data["materiais"], ["Dissilicato de lítio"])

    def test_only_administrators_can_list_clients(self):
        MedicoResponsavel.objects.create(
            cliente=self.client_one,
            nome="Dra. Teste",
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/clientes/")

        self.assertEqual(response.status_code, 200)
        first_client = next(
            item for item in response.data if item["id"] == self.client_one.pk
        )
        self.assertEqual(first_client["email_contacto"], self.client_one.utilizador.email)
        self.assertEqual(first_client["medicos_responsaveis"], ["Dra. Teste"])
        self.assertEqual(
            {item["id"] for item in response.data},
            {self.client_one.pk, self.client_two.pk},
        )
        self.assertEqual(
            set(response.data[0]),
            {
                "id",
                "nome",
                "medicos_responsaveis",
                "nif",
                "email_contacto",
                "telefone",
                "tem_conta",
                "ativo",
            },
        )
        self.assertEqual(
            self.api.post("/api/v1/clientes/", {}, format="json").status_code,
            400,
        )

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/clientes/").status_code, 403)

        self.api.force_authenticate(user=self.client_one.utilizador)
        self.assertEqual(self.api.get("/api/v1/clientes/").status_code, 403)

    def test_only_administrators_can_list_collaborators_and_permissions(self):
        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.RECECAO_TRABALHOS,
            concedida_por=self.admin,
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/colaboradores/")

        self.assertEqual(response.status_code, 200)
        collaborator_data = next(
            item for item in response.data if item["id"] == self.collaborator.pk
        )
        self.assertEqual(collaborator_data["email"], self.collaborator.email)
        self.assertEqual(
            collaborator_data["permissoes"],
            [PermissaoColaborador.Codigo.RECECAO_TRABALHOS],
        )
        self.assertEqual(
            self.api.post("/api/v1/colaboradores/", {}, format="json").status_code,
            400,
        )

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/colaboradores/").status_code, 403)

        self.api.force_authenticate(user=self.client_one.utilizador)
        self.assertEqual(self.api.get("/api/v1/colaboradores/").status_code, 403)
        self.assertEqual(
            self.api.post("/api/v1/colaboradores/", {}, format="json").status_code,
            403,
        )

    def test_administrator_can_list_registered_administrators(self):
        other_admin = self.create_user("other-admin@example.com")
        Administrador.objects.create(utilizador=other_admin, nome="Outro Admin")
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/admin/administradores/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            [
                {
                    "id": self.admin.pk,
                    "nome": "Admin",
                    "email": "admin@example.com",
                    "ativo": True,
                },
                {
                    "id": other_admin.pk,
                    "nome": "Outro Admin",
                    "email": "other-admin@example.com",
                    "ativo": True,
                },
            ],
        )

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(
            self.api.get("/api/v1/admin/administradores/").status_code,
            403,
        )

    def test_delegated_administration_permission_controls_permission_management(self):
        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/admin/administradores/").status_code, 403)

        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.GERIR_ADMINISTRADORES,
            concedida_por=self.admin,
        )
        self.assertEqual(self.api.get("/api/v1/admin/administradores/").status_code, 200)
        collaborators_response = self.api.get("/api/v1/colaboradores/")
        self.assertEqual(collaborators_response.status_code, 200)
        self.assertEqual(
            set(collaborators_response.data[0]),
            {"id", "nome", "email", "ativo", "permissoes"},
        )
        detail_response = self.api.get(
            f"/api/v1/colaboradores/{self.collaborator.pk}/"
        )
        self.assertEqual(
            set(detail_response.data),
            {"id", "nome", "email", "ativo", "permissoes"},
        )
        self.assertEqual(
            self.api.patch(
                f"/api/v1/colaboradores/{self.collaborator.pk}/",
                {"nome": "Alteração não permitida"},
                format="json",
            ).status_code,
            403,
        )

        update_response = self.api.patch(
            f"/api/v1/colaboradores/{self.collaborator.pk}/",
            {"permissoes": [PermissaoColaborador.Codigo.GERIR_CLIENTES]},
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(
            set(update_response.data),
            {"id", "nome", "email", "ativo", "permissoes"},
        )
        self.assertEqual(
            update_response.data["permissoes"],
            [PermissaoColaborador.Codigo.GERIR_CLIENTES],
        )
        self.assertEqual(self.api.get("/api/v1/clientes/").status_code, 200)
        self.assertEqual(self.api.get("/api/v1/admin/administradores/").status_code, 403)
        self.assertEqual(self.collaborator.colaborador.nome, "Técnico")

    def test_manage_notifications_permission_controls_admin_messages(self):
        self.api.force_authenticate(user=self.collaborator)
        url = "/api/v1/admin/mensagens/"
        self.assertEqual(self.api.get(url).status_code, 403)

        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.GERIR_NOTIFICACOES,
            concedida_por=self.admin,
        )

        self.assertEqual(self.api.get(url).status_code, 200)

    def test_create_work_capability_allows_reference_data_and_work_creation(self):
        self.api.force_authenticate(user=self.collaborator)
        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.CRIAR_TRABALHOS,
            concedida_por=self.admin,
        )

        clients_response = self.api.get("/api/v1/clientes/")
        collaborators_response = self.api.get("/api/v1/colaboradores/")
        self.assertEqual(clients_response.status_code, 200)
        self.assertEqual(collaborators_response.status_code, 200)
        self.assertEqual(set(clients_response.data[0]), {"id", "nome"})
        self.assertEqual(set(collaborators_response.data[0]), {"id", "nome"})
        self.assertEqual(self.api.get("/api/v1/tipos-trabalho/").status_code, 200)
        self.assertEqual(
            self.api.post("/api/v1/trabalhos/criar/", {}, format="json").status_code,
            201,
        )

    def test_manage_clients_permission_supports_database_backed_client_crud(self):
        self.api.force_authenticate(user=self.collaborator)
        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.GERIR_CLIENTES,
            concedida_por=self.admin,
        )
        payload = {
            "nome": "Clínica Delegada",
            "nif": "987654321",
            "email_contacto": "clinica-delegada@example.com",
            "password": "secure-password-123",
            "telefone": "912345678",
            "morada": "Rua de Teste, 1",
            "medicos_responsaveis": ["Dra. Teste"],
        }

        create_response = self.api.post(
            "/api/v1/clientes/",
            payload,
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)
        client_id = create_response.data["id"]
        self.assertTrue(Cliente.objects.get(pk=client_id).ativo)

        detail_response = self.api.get(f"/api/v1/clientes/{client_id}/")
        update_response = self.api.patch(
            f"/api/v1/clientes/{client_id}/",
            {"nome": "Clínica Atualizada"},
            format="json",
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.data["nome"], "Clínica Atualizada")

    def test_administrator_can_create_collaborator_and_accept_single_use_invitation(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            "/api/v1/colaboradores/",
            {
                "nome": "Joana Silva",
                "email": "JOANA@example.com",
                "telefone": "+351 912 345 678",
                "funcao_especialidade": "Técnica de prótese",
                "ativo": True,
                "permissoes": ["rececao_trabalhos"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["nome"], "Joana Silva")
        self.assertEqual(response.data["email"], "joana@example.com")
        self.assertEqual(response.data["permissoes"], ["rececao_trabalhos"])
        self.assertEqual(response["Cache-Control"], "no-store")
        collaborator = Colaborador.objects.get(utilizador__email="joana@example.com")
        self.assertEqual(collaborator.telefone, "+351 912 345 678")
        self.assertEqual(collaborator.funcao_especialidade, "Técnica de prótese")
        self.assertTrue(collaborator.ativo)
        self.assertTrue(
            PermissaoColaborador.objects.filter(
                colaborador=collaborator,
                codigo="rececao_trabalhos",
                concedida_por=self.admin,
            ).exists()
        )
        self.assertTrue(collaborator.utilizador.password_hash.startswith("!"))

        invitation_url = urlparse(response.data["link_convite"])
        token = parse_qs(invitation_url.query)["token"][0]
        invitation = Convite.objects.get(utilizador_criado=collaborator.utilizador)
        self.assertEqual(
            invitation.token_hash,
            hashlib.sha256(token.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(invitation.perfil, "colaborador")
        self.assertGreater(invitation.expira_em, django_timezone.now())

        public_api = APIClient()
        invitation.expira_em = django_timezone.now() - timedelta(seconds=1)
        invitation.save(update_fields=("expira_em",))
        expired_response = public_api.get(
            "/api/v1/convites/colaborador/",
            {"token": token},
        )
        self.assertEqual(expired_response.status_code, 400)
        invitation.expira_em = django_timezone.now() + timedelta(days=1)
        invitation.save(update_fields=("expira_em",))

        invitation_response = public_api.get(
            "/api/v1/convites/colaborador/",
            {"token": token},
        )
        self.assertEqual(invitation_response.status_code, 200)
        self.assertEqual(invitation_response.data["email"], "joana@example.com")
        self.assertEqual(invitation_response.data["nome"], "Joana Silva")

        password_data = {
            "token": token,
            "password": "secure-password-123",
            "confirm_password": "secure-password-123",
        }
        mismatch_response = public_api.post(
            "/api/v1/convites/colaborador/",
            {**password_data, "confirm_password": "different-password"},
            format="json",
        )
        self.assertEqual(mismatch_response.status_code, 400)
        self.assertIsNone(invitation.usado_em)

        accept_response = public_api.post(
            "/api/v1/convites/colaborador/",
            password_data,
            format="json",
        )
        self.assertEqual(accept_response.status_code, 200)
        collaborator.utilizador.refresh_from_db()
        invitation.refresh_from_db()
        self.assertTrue(
            check_password(
                "secure-password-123",
                collaborator.utilizador.password_hash,
            )
        )
        self.assertIsNotNone(invitation.usado_em)
        replay_response = public_api.post(
            "/api/v1/convites/colaborador/",
            password_data,
            format="json",
        )
        self.assertEqual(replay_response.status_code, 400)

    def test_collaborator_creation_rejects_duplicate_email_and_invalid_invite(self):
        self.api.force_authenticate(user=self.admin)
        response = self.api.post(
            "/api/v1/colaboradores/",
            {
                "nome": "Duplicado",
                "email": "TECNICO@example.com",
                "telefone": "912345678",
                "funcao_especialidade": "Técnico",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Colaborador.objects.filter(utilizador__email__iexact="tecnico@example.com").count(),
            1,
        )

        public_api = APIClient()
        invalid_invitation = public_api.get(
            "/api/v1/convites/colaborador/",
            {"token": "invalid-token"},
        )
        self.assertEqual(invalid_invitation.status_code, 400)

    def test_administrator_can_update_collaborator_details_and_permissions(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.patch(
            f"/api/v1/colaboradores/{self.collaborator.pk}/",
            {
                "nome": "Filipe Martins",
                "email": "filipe.martins@example.com",
                "telefone": "+351 912 440 218",
                "funcao_especialidade": "Técnico CAD/CAM",
                "ativo": False,
                "permissoes": ["rececao_trabalhos"],
                "password": "new-password-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        collaborator_profile = Colaborador.objects.get(pk=self.collaborator.pk)
        collaborator_profile.refresh_from_db()
        self.collaborator.refresh_from_db()
        self.assertEqual(collaborator_profile.nome, "Filipe Martins")
        self.assertEqual(collaborator_profile.telefone, "+351 912 440 218")
        self.assertEqual(
            collaborator_profile.funcao_especialidade,
            "Técnico CAD/CAM",
        )
        self.assertFalse(collaborator_profile.ativo)
        self.assertEqual(self.collaborator.email, "filipe.martins@example.com")
        self.assertFalse(self.collaborator.ativo)
        self.assertTrue(
            check_password("new-password-123", self.collaborator.password_hash)
        )
        self.assertEqual(response.data["id"], collaborator_profile.pk)
        self.assertEqual(response.data["permissoes"], ["rececao_trabalhos"])

        revoke_response = self.api.patch(
            f"/api/v1/colaboradores/{self.collaborator.pk}/",
            {"ativo": True, "permissoes": []},
            format="json",
        )

        self.assertEqual(revoke_response.status_code, 200)
        collaborator_profile.refresh_from_db()
        self.collaborator.refresh_from_db()
        self.assertTrue(collaborator_profile.ativo)
        self.assertTrue(self.collaborator.ativo)
        self.assertFalse(
            PermissaoColaborador.objects.filter(
                colaborador=collaborator_profile,
                codigo="rececao_trabalhos",
            ).exists()
        )

    def test_only_administrators_can_read_or_update_a_collaborator(self):
        self.api.force_authenticate(user=self.collaborator)

        detail_url = f"/api/v1/colaboradores/{self.collaborator.pk}/"
        self.assertEqual(self.api.get(detail_url).status_code, 403)
        self.assertEqual(
            self.api.patch(detail_url, {"nome": "Não autorizado"}).status_code,
            403,
        )

    def test_administrator_can_list_pending_clients_and_collaborators(self):
        client_user, _ = self.create_pending_client(
            "pendente-cliente@example.com",
            "333333333",
        )
        collaborator_user, _ = self.create_pending_collaborator(
            "pendente-colaborador@example.com"
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/utilizadores/pendentes/")

        self.assertEqual(response.status_code, 200)
        pending = {item["id"]: item for item in response.data}
        self.assertEqual(set(pending), {client_user.pk, collaborator_user.pk})
        self.assertEqual(pending[client_user.pk]["perfil"], "Cliente")
        self.assertEqual(pending[client_user.pk]["nome"], client_user.email)
        self.assertEqual(
            pending[collaborator_user.pk]["perfil"],
            "Colaborador",
        )
        self.assertEqual(
            set(pending[client_user.pk]),
            {"id", "email", "nome", "perfil", "criado_em"},
        )

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/utilizadores/pendentes/").status_code, 403)

    def test_users_only_receive_their_own_notifications(self):
        admin_notification = self.create_notification(
            self.admin,
            "Notificação do administrador",
        )
        client_notification = self.create_notification(
            self.client_one.utilizador,
            "Notificação do cliente",
        )
        self.create_notification(self.collaborator, "Notificação do colaborador")

        self.api.force_authenticate(user=self.admin)
        admin_response = self.api.get("/api/v1/notificacoes/")
        self.assertEqual(admin_response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in admin_response.data],
            [admin_notification.pk],
        )
        self.assertEqual(
            set(admin_response.data[0]),
            {
                "id",
                "tipo",
                "titulo",
                "conteudo",
                "trabalho",
                "criada_em",
                "lida_em",
            },
        )

        self.api.force_authenticate(user=self.client_one.utilizador)
        client_response = self.api.get("/api/v1/notificacoes/")
        self.assertEqual(client_response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in client_response.data],
            [client_notification.pk],
        )

    def test_users_can_mark_only_their_own_notifications_as_read(self):
        own_notification = self.create_notification(
            self.admin,
            "Notificação própria",
        )
        other_notification = self.create_notification(
            self.client_one.utilizador,
            "Notificação de outro utilizador",
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            f"/api/v1/notificacoes/{own_notification.pk}/ler/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data["lida_em"])
        own_notification.refresh_from_db()
        self.assertIsNotNone(own_notification.lida_em)
        repeated_response = self.api.post(
            f"/api/v1/notificacoes/{own_notification.pk}/ler/"
        )
        self.assertEqual(repeated_response.status_code, 200)
        self.assertEqual(
            repeated_response.data["lida_em"],
            response.data["lida_em"],
        )
        self.assertEqual(
            self.api.post(
                f"/api/v1/notificacoes/{other_notification.pk}/ler/"
            ).status_code,
            404,
        )

    def test_stage_templates_are_only_available_to_administrators(self):
        self.api.force_authenticate(user=self.admin)

        type_response = self.api.get("/api/v1/tipos-trabalho/")
        stages_response = self.api.get(
            f"/api/v1/tipos-trabalho/{self.work_type.pk}/etapas/"
        )

        self.assertEqual(type_response.status_code, 200)
        self.assertEqual(type_response.data[0]["nome"], self.work_type.nome)
        self.assertEqual(stages_response.status_code, 200)
        self.assertEqual(stages_response.data, [])

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/tipos-trabalho/").status_code, 403)
        self.assertEqual(
            self.api.get(
                f"/api/v1/tipos-trabalho/{self.work_type.pk}/etapas/"
            ).status_code,
            403,
        )

    def test_adding_stage_adds_it_to_open_works_of_that_type(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            f"/api/v1/tipos-trabalho/{self.work_type.pk}/etapas/",
            {"nome_etapa": "Polimento"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        template = TemplateEtapa.objects.get(pk=response.data["id"])
        self.assertEqual(template.ordem, 1)
        self.assertTrue(template.ativa)
        stages = EtapaTrabalho.objects.filter(template_etapa=template)
        self.assertEqual(
            set(stages.values_list("trabalho_id", flat=True)),
            {
                self.client_work.pk,
                self.other_client_work.pk,
                self.review_work.pk,
            },
        )
        self.assertTrue(
            all(stage.estado == "pendente" and stage.ativa for stage in stages)
        )
        self.assertFalse(
            EtapaTrabalho.objects.filter(
                template_etapa=template,
                trabalho=self.completed_work,
            ).exists()
        )

    def test_new_work_receives_the_configured_stage_templates(self):
        self.create_template_stage("Moldagem", 1)
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            "/api/v1/trabalhos/criar/",
            {
                "client_id": self.client_one.pk,
                "work_type": self.work_type.nome,
                "patient_name": "Paciente novo",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        stage = EtapaTrabalho.objects.get(trabalho_id=response.data["id"])
        self.assertEqual(stage.nome, "Moldagem")
        self.assertEqual(stage.estado, "pendente")
        self.assertTrue(stage.ativa)

    def test_staff_can_read_execution_and_administrator_can_assign_stage(self):
        template = self.create_template_stage("Acabamento", 1)
        stage = self.create_work_stage(
            self.client_work,
            template,
            "Acabamento",
            1,
            state="pendente",
        )
        self.api.force_authenticate(user=self.admin)

        execution_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        self.assertEqual(execution_response.status_code, 200)
        self.assertEqual(execution_response.data["etapas"][0]["estado"], "pendente")
        self.assertEqual(execution_response.data["etapas"][0]["responsavel_id"], None)

        assignment_response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {
                "acao": "atribuir",
                "etapa_id": stage.pk,
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )
        self.assertEqual(assignment_response.status_code, 200)
        stage.refresh_from_db()
        self.assertEqual(stage.estado, "em_progresso")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).colaborador_id,
            self.collaborator.pk,
        )
        self.assertEqual(
            Auditoria.objects.filter(
                trabalho=self.client_work,
                entidade="etapa_trabalho",
                entidade_id=stage.pk,
                acao="atualizar",
            ).count(),
            1,
        )

        self.api.force_authenticate(user=self.collaborator)
        collaborator_execution = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        self.assertEqual(collaborator_execution.status_code, 200)
        self.assertEqual(
            collaborator_execution.data["etapa_atual"]["responsavel_id"],
            self.collaborator.pk,
        )

    def test_administrator_can_select_a_template_stage_and_assign_its_collaborator(self):
        template = self.create_template_stage("Acabamento", 1)
        url = f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/"
        self.api.force_authenticate(user=self.admin)

        execution_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        self.assertEqual(
            execution_response.data["etapas_modelo_disponiveis"][0]["id"],
            template.pk,
        )
        response = self.api.post(
            url,
            {
                "acao": "atribuir",
                "template_etapa_id": template.pk,
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        stage = EtapaTrabalho.objects.get(
            trabalho=self.client_work,
            template_etapa=template,
        )
        self.assertEqual(stage.estado, "em_progresso")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).colaborador_id,
            self.collaborator.pk,
        )

    def test_only_one_work_stage_can_be_active_at_a_time(self):
        active_template = self.create_template_stage("Planeamento", 1)
        next_template = self.create_template_stage("Acabamento", 2)
        active_stage = self.create_work_stage(
            self.client_work,
            active_template,
            "Planeamento",
            1,
            state="em_progresso",
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {
                "acao": "atribuir",
                "template_etapa_id": next_template.pk,
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(
            EtapaTrabalho.objects.filter(pk=active_stage.pk).exists()
        )
        self.assertFalse(
            EtapaTrabalho.objects.filter(
                trabalho=self.client_work,
                template_etapa=next_template,
            ).exists()
        )

    def test_administrator_can_create_a_work_specific_stage_and_assign_it(self):
        url = f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/"
        self.api.force_authenticate(user=self.admin)

        execution_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        self.assertEqual(execution_response.data["etapas"], [])
        self.assertEqual(execution_response.data["etapas_modelo_disponiveis"], [])

        response = self.api.post(
            url,
            {
                "acao": "atribuir",
                "etapa_nome": "Acabamento personalizado",
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        stage = EtapaTrabalho.objects.get(trabalho=self.client_work)
        self.assertIsNone(stage.template_etapa_id)
        self.assertEqual(stage.nome, "Acabamento personalizado")
        self.assertEqual(stage.ordem, 1)
        self.assertEqual(stage.estado, "em_progresso")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).colaborador_id,
            self.collaborator.pk,
        )

    def test_manage_work_permission_can_create_and_assign_a_work_specific_stage(self):
        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.GERIR_TRABALHOS,
            concedida_por=self.admin,
        )
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {
                "acao": "atribuir",
                "etapa_nome": "Etapa delegada",
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        stage = EtapaTrabalho.objects.get(trabalho=self.client_work)
        self.assertEqual(stage.nome, "Etapa delegada")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).colaborador_id,
            self.collaborator.pk,
        )

    def test_collaborator_cannot_create_a_work_specific_stage(self):
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {"acao": "assumir", "etapa_nome": "Etapa exclusiva"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(EtapaTrabalho.objects.filter(trabalho=self.client_work).exists())

    def test_collaborator_can_select_and_assume_a_template_stage(self):
        template = self.create_template_stage("Moldagem", 1)
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {"acao": "assumir", "template_etapa_id": template.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        stage = EtapaTrabalho.objects.get(
            trabalho=self.client_work,
            template_etapa=template,
        )
        self.assertEqual(stage.estado, "em_progresso")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).colaborador_id,
            self.collaborator.pk,
        )

    def test_collaborator_cannot_access_closed_work_execution(self):
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.get(
            f"/api/v1/trabalhos/{self.completed_work.pk}/execucao/"
        )

        self.assertEqual(response.status_code, 404)

    def test_collaborator_can_assume_and_complete_with_an_unordered_next_stage(self):
        first_template = self.create_template_stage("Moldagem", 1)
        next_template = self.create_template_stage("Acabamento", 2)
        first_stage = self.create_work_stage(
            self.client_work,
            first_template,
            "Moldagem",
            1,
            state="pendente",
        )
        next_stage = self.create_work_stage(
            self.client_work,
            next_template,
            "Acabamento",
            2,
            state="pendente",
        )
        self.api.force_authenticate(user=self.collaborator)
        url = f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/"

        claim_response = self.api.post(
            url,
            {"acao": "assumir", "etapa_id": first_stage.pk},
            format="json",
        )
        self.assertEqual(claim_response.status_code, 200)

        complete_response = self.api.post(
            url,
            {
                "acao": "concluir",
                "etapa_id": first_stage.pk,
                "etapa_seguinte_id": next_stage.pk,
                "colaborador_seguinte_id": self.collaborator.pk,
            },
            format="json",
        )
        self.assertEqual(complete_response.status_code, 200)
        first_stage.refresh_from_db()
        next_stage.refresh_from_db()
        self.client_work.refresh_from_db()
        self.assertEqual(first_stage.estado, "concluida")
        self.assertEqual(next_stage.estado, "em_progresso")
        self.assertEqual(self.client_work.estado, "em_progresso")
        self.assertEqual(
            list(
                RegistoEtapa.objects.filter(etapa_trabalho=first_stage)
                .values_list("resultado", flat=True)
            ),
            ["concluido"],
        )
        self.assertEqual(
            list(
                RegistoEtapa.objects.filter(etapa_trabalho=next_stage)
                .values_list("resultado", flat=True)
            ),
            ["encaminhado"],
        )

    def test_completing_billing_stage_keeps_work_open_until_admin_finalizes(self):
        billing_template = self.create_template_stage("Faturação", 1)
        billing_stage = self.create_work_stage(
            self.client_work,
            billing_template,
            "Faturação",
            1,
            state="em_progresso",
        )
        self.api.force_authenticate(user=self.admin)
        stage_response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {"acao": "concluir", "etapa_id": billing_stage.pk},
            format="json",
        )
        self.assertEqual(stage_response.status_code, 200)
        self.client_work.refresh_from_db()
        self.assertEqual(self.client_work.estado, "em_progresso")
        self.assertIsNone(self.client_work.data_finalizacao)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/concluir/",
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["estado"], "Concluído")
        self.client_work.refresh_from_db()
        self.assertEqual(self.client_work.estado, "concluido")
        self.assertIsNotNone(self.client_work.data_finalizacao)
        self.assertTrue(
            Auditoria.objects.filter(
                trabalho=self.client_work,
                entidade="trabalho",
                detalhes__acao="trabalho_concluido",
            ).exists()
        )

    def test_work_cannot_be_finalized_before_billing_or_other_active_stages(self):
        billing_template = self.create_template_stage("Faturação", 1)
        other_template = self.create_template_stage("Acabamento", 2)
        billing_stage = self.create_work_stage(
            self.client_work,
            billing_template,
            "Faturação",
            1,
            state="pendente",
        )
        other_stage = self.create_work_stage(
            self.client_work,
            other_template,
            "Acabamento",
            2,
            state="pendente",
        )
        self.api.force_authenticate(user=self.admin)
        url = f"/api/v1/trabalhos/{self.client_work.pk}/concluir/"

        response = self.api.post(url, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Faturação", response.data["detail"])

        billing_stage.estado = "concluida"
        billing_stage.save(update_fields=("estado",))
        response = self.api.post(url, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("todas as etapas ativas", response.data["detail"])

        other_stage.estado = "concluida"
        other_stage.save(update_fields=("estado",))
        response = self.api.post(url, format="json")
        self.assertEqual(response.status_code, 200)

    def test_standby_and_reopen_keep_stage_open_without_responsible(self):
        template = self.create_template_stage("Polimento", 1)
        stage = self.create_work_stage(
            self.client_work,
            template,
            "Polimento",
            1,
            state="pendente",
        )
        url = f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/"
        self.api.force_authenticate(user=self.admin)
        self.assertEqual(
            self.api.post(
                url,
                {
                    "acao": "atribuir",
                    "etapa_id": stage.pk,
                    "colaborador_id": self.collaborator.pk,
                },
                format="json",
            ).status_code,
            200,
        )

        self.api.force_authenticate(user=self.collaborator)
        standby_response = self.api.post(
            url,
            {
                "acao": "standby",
                "etapa_id": stage.pk,
                "justificacao": "A aguardar material",
            },
            format="json",
        )
        self.assertEqual(standby_response.status_code, 200)
        stage.refresh_from_db()
        self.client_work.refresh_from_db()
        self.assertEqual(stage.estado, "standby")
        self.assertEqual(self.client_work.estado, "standby")

        reopen_response = self.api.post(
            url,
            {"acao": "cancelar", "etapa_id": stage.pk},
            format="json",
        )
        self.assertEqual(reopen_response.status_code, 200)
        stage.refresh_from_db()
        self.client_work.refresh_from_db()
        self.assertEqual(stage.estado, "pendente")
        self.assertEqual(self.client_work.estado, "em_progresso")
        self.assertEqual(
            RegistoEtapa.objects.get(etapa_trabalho=stage).resultado,
            "standby",
        )
        self.assertTrue(
            Auditoria.objects.filter(
                trabalho=self.client_work,
                entidade_id=stage.pk,
                detalhes__acao="cancelar",
            ).exists()
        )
        execution_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        self.assertIsNone(execution_response.data["etapas"][0]["responsavel_id"])

    def test_only_assigned_collaborator_can_update_stage(self):
        template = self.create_template_stage("Moldagem", 1)
        stage = self.create_work_stage(
            self.client_work,
            template,
            "Moldagem",
            1,
            state="pendente",
        )
        other_user = self.create_user("outro-tecnico@example.com")
        Colaborador.objects.create(
            utilizador=other_user,
            nome="Outro técnico",
            ativo=True,
        )
        self.api.force_authenticate(user=self.admin)
        self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {
                "acao": "atribuir",
                "etapa_id": stage.pk,
                "colaborador_id": self.collaborator.pk,
            },
            format="json",
        )

        self.api.force_authenticate(user=other_user)
        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/etapa/",
            {"acao": "cancelar", "etapa_id": stage.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        stage.refresh_from_db()
        self.assertEqual(stage.estado, "em_progresso")

    def test_notes_are_persisted_as_internal(self):
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/",
            {"conteudo": "Verificar o ajuste da peça."},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["visivel_cliente"])
        self.assertTrue(
            Nota.objects.filter(
                trabalho=self.client_work,
                autor=self.collaborator,
                conteudo="Verificar o ajuste da peça.",
                visivel_cliente=False,
            ).exists()
        )

    def test_staff_can_share_notes_and_change_their_visibility(self):
        self.api.force_authenticate(user=self.collaborator)
        shared_response = self.api.post(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/",
            {
                "conteudo": "A peça está pronta para levantamento.",
                "visivel_cliente": True,
            },
            format="json",
        )
        private_note = Nota.objects.create(
            trabalho=self.client_work,
            autor=self.collaborator,
            conteudo="Nota interna",
            visivel_cliente=False,
            criada_em=django_timezone.now(),
            atualizada_em=django_timezone.now(),
        )
        private_file = Ficheiro.objects.create(
            trabalho=self.client_work,
            enviado_por=self.collaborator,
            nome_original="modelo.stl",
            chave_armazenamento="trabalhos/visibilidade/modelo.stl",
            tipo_mime="model/stl",
            categoria="documento",
            tamanho_bytes=100,
            visivel_cliente=False,
            enviado_em=django_timezone.now(),
        )

        self.assertEqual(shared_response.status_code, 201)
        self.assertTrue(shared_response.data["visivel_cliente"])
        toggle_response = self.api.patch(
            f"/api/v1/trabalhos/{self.client_work.pk}/conteudo/nota/"
            f"{private_note.pk}/visibilidade/",
            {"visivel_cliente": True},
            format="json",
        )
        self.assertEqual(toggle_response.status_code, 200)
        self.assertTrue(toggle_response.data["visivel_cliente"])
        file_toggle_response = self.api.patch(
            f"/api/v1/trabalhos/{self.client_work.pk}/conteudo/ficheiro/"
            f"{private_file.pk}/visibilidade/",
            {"visivel_cliente": True},
            format="json",
        )
        self.assertEqual(file_toggle_response.status_code, 200)
        self.assertTrue(file_toggle_response.data["visivel_cliente"])

        self.api.force_authenticate(user=self.client_one.utilizador)
        shared_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/partilhado/"
        )
        self.assertEqual(shared_response.status_code, 200)
        self.assertEqual(
            {item["conteudo"] for item in shared_response.data["notas"]},
            {"A peça está pronta para levantamento.", "Nota interna"},
        )
        self.assertEqual(
            [item["id"] for item in shared_response.data["ficheiros"]],
            [private_file.pk],
        )
        self.api.force_authenticate(user=self.collaborator)
        history_response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )
        history_titles = {
            entry["titulo"] for entry in history_response.data["atividade"]
        }
        self.assertIn("Nota partilhada com o cliente", history_titles)
        self.assertIn("Ficheiro partilhado com o cliente", history_titles)
        self.api.force_authenticate(user=self.client_one.utilizador)
        self.assertEqual(
            self.api.get(
                f"/api/v1/trabalhos/{self.other_client_work.pk}/partilhado/"
            ).status_code,
            404,
        )

    def test_photograph_upload_is_stored_locally_and_downloaded_authenticated(self):
        image_bytes = b"\x89PNG\r\n\x1a\nPNG content"
        self.api.force_authenticate(user=self.admin)

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                upload_response = self.api.post(
                    f"/api/v1/trabalhos/{self.client_work.pk}/ficheiros/",
                    {
                        "ficheiro": SimpleUploadedFile(
                            "ajuste.png",
                            image_bytes,
                            content_type="image/png",
                        )
                    },
                    format="multipart",
                )
                self.assertEqual(upload_response.status_code, 201)
                file_record = Ficheiro.objects.get(pk=upload_response.data["id"])
                self.assertEqual(file_record.categoria, "fotografia")
                self.assertEqual(file_record.tamanho_bytes, len(image_bytes))

                download_response = self.api.get(upload_response.data["url"])
                self.assertEqual(download_response.status_code, 200)
                self.assertEqual(b"".join(download_response.streaming_content), image_bytes)
                download_response.close()

    def test_staff_can_delete_uploaded_file_and_keep_deletion_in_history(self):
        self.api.force_authenticate(user=self.admin)

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                upload_response = self.api.post(
                    f"/api/v1/trabalhos/{self.client_work.pk}/ficheiros/",
                    {
                        "ficheiro": SimpleUploadedFile(
                            "molde.pdf",
                            b"%PDF-1.4 test document",
                            content_type="application/pdf",
                        )
                    },
                    format="multipart",
                )
                self.assertEqual(upload_response.status_code, 201)
                file_record = Ficheiro.objects.get(pk=upload_response.data["id"])
                self.assertTrue(default_storage.exists(file_record.chave_armazenamento))

                self.api.force_authenticate(user=self.client_one.utilizador)
                forbidden_response = self.api.delete(
                    f"/api/v1/trabalhos/{self.client_work.pk}/"
                    f"ficheiros/{file_record.pk}/"
                )
                self.assertEqual(forbidden_response.status_code, 403)
                self.assertTrue(default_storage.exists(file_record.chave_armazenamento))

                self.api.force_authenticate(user=self.admin)
                delete_response = self.api.delete(
                    f"/api/v1/trabalhos/{self.client_work.pk}/"
                    f"ficheiros/{file_record.pk}/"
                )

                self.assertEqual(delete_response.status_code, 204)
                self.assertFalse(
                    Ficheiro.objects.filter(pk=file_record.pk).exists()
                )
                self.assertFalse(default_storage.exists(file_record.chave_armazenamento))

                history_response = self.api.get(
                    f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
                )
                deleted_event = next(
                    event
                    for event in history_response.data["atividade"]
                    if event["titulo"] == "Ficheiro eliminado"
                )
                self.assertIn("molde.pdf", deleted_event["detalhe"])
                self.assertIn("Interno", deleted_event["detalhe"])

    def test_client_can_download_shared_files_but_not_private_or_other_clients_files(self):
        self.api.force_authenticate(user=self.admin)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                shared_upload = self.api.post(
                    f"/api/v1/trabalhos/{self.client_work.pk}/ficheiros/",
                    {
                        "ficheiro": SimpleUploadedFile(
                            "scan_intraoral.stl",
                            b"solid scan\nendsolid scan",
                            content_type="model/stl",
                        ),
                        "visivel_cliente": "true",
                    },
                    format="multipart",
                )
                private_upload = self.api.post(
                    f"/api/v1/trabalhos/{self.client_work.pk}/ficheiros/",
                    {
                        "ficheiro": SimpleUploadedFile(
                            "ajuste.stl",
                            b"solid internal\nendsolid internal",
                            content_type="model/stl",
                        ),
                    },
                    format="multipart",
                )

                self.assertEqual(shared_upload.status_code, 201)
                self.assertEqual(private_upload.status_code, 201)
                self.assertEqual(
                    Ficheiro.objects.get(pk=shared_upload.data["id"]).categoria,
                    "documento",
                )

                self.api.force_authenticate(user=self.client_one.utilizador)
                shared_content = self.api.get(
                    f"/api/v1/trabalhos/{self.client_work.pk}/partilhado/"
                )
                self.assertEqual(shared_content.status_code, 200)
                self.assertEqual(
                    [item["id"] for item in shared_content.data["ficheiros"]],
                    [shared_upload.data["id"]],
                )
                shared_download = self.api.get(shared_upload.data["url"])
                self.assertEqual(shared_download.status_code, 200)
                self.assertEqual(
                    b"".join(shared_download.streaming_content),
                    b"solid scan\nendsolid scan",
                )
                shared_download.close()
                self.assertEqual(
                    self.api.get(private_upload.data["url"]).status_code,
                    404,
                )

                self.api.force_authenticate(user=self.client_two.utilizador)
                self.assertEqual(
                    self.api.get(shared_upload.data["url"]).status_code,
                    404,
                )

    def test_activity_history_includes_acceptance_stages_notes_and_files(self):
        accepted_at = django_timezone.now() - timedelta(days=2)
        order = self.client_work.encomenda
        order.aceite_por = self.admin
        order.data_aceitacao = accepted_at
        order.save(update_fields=("aceite_por", "data_aceitacao"))

        stage_at = accepted_at + timedelta(days=1)
        Auditoria.objects.create(
            utilizador=self.collaborator,
            trabalho=self.client_work,
            origem="backoffice",
            entidade="etapa_trabalho",
            entidade_id=1,
            acao="atualizar",
            detalhes={
                "acao": "assumir",
                "etapa": "Fresagem CAD/CAM",
                "estado_anterior": "pendente",
                "estado_novo": "em_progresso",
                "colaborador_id": self.collaborator.pk,
            },
            data_hora=stage_at,
        )
        Nota.objects.create(
            trabalho=self.client_work,
            autor=self.collaborator,
            conteudo="Registo interno",
            visivel_cliente=False,
            criada_em=stage_at + timedelta(hours=1),
            atualizada_em=stage_at + timedelta(hours=1),
        )
        Ficheiro.objects.create(
            trabalho=self.client_work,
            enviado_por=self.collaborator,
            nome_original="modelo.stl",
            chave_armazenamento="trabalhos/historico/modelo.stl",
            tipo_mime="model/stl",
            categoria="documento",
            tamanho_bytes=100,
            visivel_cliente=False,
            enviado_em=stage_at + timedelta(hours=2),
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.get(
            f"/api/v1/trabalhos/{self.client_work.pk}/execucao/"
        )

        self.assertEqual(response.status_code, 200)
        activity = response.data["atividade"]
        self.assertEqual(
            [entry["titulo"] for entry in activity],
            [
                "Trabalho aceite",
                "Etapa assumida",
                "Nota adicionada",
                "Ficheiro carregado",
            ],
        )
        self.assertEqual(activity[0]["autor"], "Admin")
        self.assertEqual(activity[1]["autor"], "Técnico")
        self.assertIn("Por Iniciar → Em Processamento", activity[1]["detalhe"])
        self.assertIn("Fresagem CAD/CAM", activity[1]["detalhe"])
        self.assertIn("modelo.stl", activity[3]["detalhe"])
        self.assertNotIn("Registo interno", str(activity))

    def test_stage_edits_propagate_only_to_open_work_and_preserve_progress(self):
        template = self.create_template_stage("Acabamento", 1)
        open_stage = self.create_work_stage(
            self.client_work,
            template,
            "Acabamento",
            1,
            state="Em Processamento",
        )
        completed_stage = self.create_work_stage(
            self.completed_work,
            template,
            "Acabamento",
            1,
            state="Concluído",
        )
        old_open_updated_at = open_stage.atualizada_em
        self.api.force_authenticate(user=self.admin)

        response = self.api.patch(
            f"/api/v1/etapas-template/{template.pk}/",
            {"nome_etapa": "Polimento final", "ativa": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        open_stage.refresh_from_db()
        completed_stage.refresh_from_db()
        self.assertEqual(open_stage.nome, "Polimento final")
        self.assertFalse(open_stage.ativa)
        self.assertEqual(open_stage.estado, "Em Processamento")
        self.assertGreater(open_stage.atualizada_em, old_open_updated_at)
        self.assertEqual(completed_stage.nome, "Acabamento")
        self.assertTrue(completed_stage.ativa)
        self.assertEqual(completed_stage.estado, "Concluído")

    def test_reordering_template_updates_open_work_order_only(self):
        first_template = self.create_template_stage("Moldagem", 1)
        second_template = self.create_template_stage("Acabamento", 2)
        open_first = self.create_work_stage(
            self.client_work,
            first_template,
            "Moldagem",
            1,
        )
        open_second = self.create_work_stage(
            self.client_work,
            second_template,
            "Acabamento",
            2,
        )
        completed_first = self.create_work_stage(
            self.completed_work,
            first_template,
            "Moldagem",
            1,
        )
        completed_second = self.create_work_stage(
            self.completed_work,
            second_template,
            "Acabamento",
            2,
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.patch(
            f"/api/v1/etapas-template/{second_template.pk}/",
            {"ordem": 1},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        first_template.refresh_from_db()
        second_template.refresh_from_db()
        open_first.refresh_from_db()
        open_second.refresh_from_db()
        completed_first.refresh_from_db()
        completed_second.refresh_from_db()
        self.assertEqual((second_template.ordem, first_template.ordem), (1, 2))
        self.assertEqual((open_second.ordem, open_first.ordem), (1, 2))
        self.assertEqual((completed_first.ordem, completed_second.ordem), (1, 2))

    def test_administrator_approval_activates_user_and_profile(self):
        client_user, client_profile = self.create_pending_client(
            "aprovar-cliente@example.com",
            "444444444",
        )
        collaborator_user, collaborator_profile = self.create_pending_collaborator(
            "aprovar-colaborador@example.com"
        )
        self.api.force_authenticate(user=self.admin)

        client_response = self.api.post(
            f"/api/v1/utilizadores/{client_user.pk}/aprovar/"
        )
        collaborator_response = self.api.post(
            f"/api/v1/utilizadores/{collaborator_user.pk}/aprovar/"
        )

        self.assertEqual(client_response.status_code, 200)
        self.assertEqual(collaborator_response.status_code, 200)
        client_user.refresh_from_db()
        client_profile.refresh_from_db()
        collaborator_user.refresh_from_db()
        collaborator_profile.refresh_from_db()
        self.assertTrue(client_user.ativo)
        self.assertTrue(client_profile.ativo)
        self.assertTrue(collaborator_user.ativo)
        self.assertTrue(collaborator_profile.ativo)

    def test_rejecting_pending_client_removes_request_and_preserves_audit_records(self):
        user, profile = self.create_pending_client(
            "rejeitar-cliente@example.com",
            "555555555",
        )
        now = django_timezone.now()
        registration = RegistoUtilizador.objects.create(
            utilizador=user,
            criado_em=now,
        )
        login_attempt = TentativaLogin.objects.create(
            utilizador=user,
            email_tentado=user.email,
            sucesso=False,
            tentada_em=now,
        )
        audit = Auditoria.objects.create(
            utilizador=user,
            entidade="utilizador",
            entidade_id=user.pk,
            acao="registo",
            data_hora=now,
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.delete(
            f"/api/v1/utilizadores/{user.pk}/rejeitar/"
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Utilizador.objects.filter(pk=user.pk).exists())
        self.assertFalse(Cliente.objects.filter(pk=profile.pk).exists())
        self.assertFalse(RegistoUtilizador.objects.filter(pk=registration.pk).exists())
        login_attempt.refresh_from_db()
        audit.refresh_from_db()
        self.assertIsNone(login_attempt.utilizador)
        self.assertIsNone(audit.utilizador)

    def test_rejecting_pending_client_with_orders_keeps_account_intact(self):
        user, profile = self.create_pending_client(
            "com-trabalho@example.com",
            "666666666",
        )
        Encomenda.objects.create(
            cliente=profile,
            criada_por=self.admin,
            paciente_nome="Paciente",
            estado="aceite",
            data_criacao=django_timezone.now(),
        )
        self.api.force_authenticate(user=self.admin)

        response = self.api.delete(
            f"/api/v1/utilizadores/{user.pk}/rejeitar/"
        )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(Utilizador.objects.filter(pk=user.pk, ativo=False).exists())
        self.assertTrue(Cliente.objects.filter(pk=profile.pk, ativo=False).exists())

    def test_account_without_inactive_profile_cannot_be_approved(self):
        user = self.create_user("sem-perfil-pendente@example.com", active=False)
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(f"/api/v1/utilizadores/{user.pk}/aprovar/")

        self.assertEqual(response.status_code, 404)
        user.refresh_from_db()
        self.assertFalse(user.ativo)

    def test_account_without_a_profile_cannot_list_works(self):
        user = self.create_user("sem-perfil@example.com")
        self.api.force_authenticate(user=user)

        response = self.api.get("/api/v1/trabalhos/")

        self.assertEqual(response.status_code, 403)

    def test_work_endpoint_does_not_allow_writes_yet(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.post("/api/v1/trabalhos/", {}, format="json")

        self.assertEqual(response.status_code, 405)

    def test_admin_history_lists_completed_works_from_database(self):
        self.api.force_authenticate(user=self.admin)

        response = self.api.get("/api/v1/trabalhos/realizados/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.completed_work.pk],
        )

    def test_admin_can_reopen_completed_work_for_repair(self):
        template = self.create_template_stage("Acabamento", 1)
        completed_stage = self.create_work_stage(
            self.completed_work,
            template,
            "Acabamento",
            1,
            state="concluida",
        )
        self.completed_work.data_finalizacao = django_timezone.now()
        self.completed_work.save(update_fields=("data_finalizacao",))
        self.api.force_authenticate(user=self.admin)

        response = self.api.post(
            f"/api/v1/trabalhos/{self.completed_work.pk}/reabrir/"
        )

        self.assertEqual(response.status_code, 200)
        self.completed_work.refresh_from_db()
        self.assertEqual(self.completed_work.estado, "em_progresso")
        self.assertIsNone(self.completed_work.data_finalizacao)
        completed_stage.refresh_from_db()
        self.assertEqual(completed_stage.estado, "concluida")
        repair_stage = EtapaTrabalho.objects.get(pk=response.data["etapa_id"])
        self.assertEqual(repair_stage.nome, "Reparação / manutenção")
        self.assertEqual(repair_stage.ordem, 2)
        self.assertEqual(repair_stage.estado, "pendente")
        self.assertTrue(
            Auditoria.objects.filter(
                trabalho=self.completed_work,
                detalhes__acao="trabalho_reaberto_reparacao",
            ).exists()
        )
        self.assertEqual(
            self.api.post(
                f"/api/v1/trabalhos/{self.completed_work.pk}/reabrir/"
            ).status_code,
            400,
        )

        self.api.force_authenticate(user=self.client_one.utilizador)
        self.assertEqual(
            self.api.post(
                f"/api/v1/trabalhos/{self.completed_work.pk}/reabrir/"
            ).status_code,
            403,
        )
        self.api.force_authenticate(user=self.collaborator)
        collaborator_works = self.api.get("/api/v1/trabalhos/")
        self.assertIn(
            self.completed_work.pk,
            {item["id"] for item in collaborator_works.data},
        )

    def test_collaborator_without_reception_permission_is_denied(self):
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.get("/api/v1/encomendas/rececao/")

        self.assertEqual(response.status_code, 403)

    def test_administrator_can_grant_and_revoke_reception_permission(self):
        self.api.force_authenticate(user=self.admin)
        url = f"/api/v1/permissoes/colaboradores/{self.collaborator.pk}/"

        grant_response = self.api.post(
            url,
            {"codigo": PermissaoColaborador.Codigo.RECECAO_TRABALHOS},
            format="json",
        )
        duplicate_response = self.api.post(
            url,
            {"codigo": PermissaoColaborador.Codigo.RECECAO_TRABALHOS},
            format="json",
        )

        self.assertEqual(grant_response.status_code, 201)
        self.assertEqual(duplicate_response.status_code, 201)
        self.assertEqual(PermissaoColaborador.objects.count(), 1)

        revoke_response = self.api.delete(
            f"{url}{PermissaoColaborador.Codigo.RECECAO_TRABALHOS}/"
        )

        self.assertEqual(revoke_response.status_code, 204)
        self.assertEqual(PermissaoColaborador.objects.count(), 0)

    def test_reception_permission_exposes_only_pending_orders(self):
        Encomenda.objects.create(
            cliente=self.client_one,
            criada_por=self.admin,
            aceite_por=self.admin,
            paciente_nome="Pedido já aceite",
            estado="pendente",
            data_criacao=django_timezone.now(),
            data_aceitacao=django_timezone.now(),
        )
        PermissaoColaborador.objects.create(
            colaborador_id=self.collaborator.pk,
            codigo=PermissaoColaborador.Codigo.RECECAO_TRABALHOS,
            concedida_por=self.admin,
        )
        self.api.force_authenticate(user=self.collaborator)

        response = self.api.get("/api/v1/encomendas/rececao/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.pending_order.pk],
        )

    def test_client_cannot_manage_collaborator_permissions(self):
        self.api.force_authenticate(user=self.client_one.utilizador)

        response = self.api.post(
            f"/api/v1/permissoes/colaboradores/{self.collaborator.pk}/",
            {"codigo": PermissaoColaborador.Codigo.RECECAO_TRABALHOS},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_client_can_read_and_update_only_its_billing_profile(self):
        self.api.force_authenticate(user=self.client_one.utilizador)

        profile_response = self.api.get("/api/v1/cliente/perfil/")
        update_response = self.api.patch(
            "/api/v1/cliente/perfil/",
            {
                "nome": "Clínica Um",
                "nif": "999999999",
                "email_contacto": "faturacao@example.com",
                "telefone": "210000000",
                "morada": "Rua do Laboratório, 1",
            },
            format="json",
        )

        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(profile_response.data["nif"], "111111111")
        self.assertEqual(update_response.status_code, 200)
        self.client_one.refresh_from_db()
        self.assertEqual(self.client_one.nome, "Clínica Um")
        self.assertEqual(self.client_one.email_contacto, "faturacao@example.com")
        self.assertEqual(self.client_one.morada, "Rua do Laboratório, 1")

        self.api.force_authenticate(user=self.collaborator)
        self.assertEqual(self.api.get("/api/v1/cliente/perfil/").status_code, 403)

    def test_client_request_is_saved_pending_and_hidden_from_collaborator_until_acceptance(self):
        material = Material.objects.create(nome="Zircónia", ativo=True)
        template = self.create_template_stage("Fresagem", 1)
        self.api.force_authenticate(user=self.client_one.utilizador)

        catalog_response = self.api.get("/api/v1/cliente/catalogo/")
        response = self.api.post(
            "/api/v1/cliente/pedidos/",
            {
                "paciente_nome": "Paciente Pedido",
                "paciente_idade": 34,
                "paciente_sexo": "F",
                "tipo_trabalho_id": self.work_type.pk,
                "natureza": "Prótese fixa",
                "material_ids": [material.pk],
                "dentes": [11, 21],
                "cor": "A2",
                "observacoes": "Pedido de teste",
                "data_proxima_consulta": "2027-01-15",
                "data_limite": "2027-01-10",
                "prioridade": "Urgente",
            },
            format="json",
        )

        self.assertEqual(catalog_response.status_code, 200)
        self.assertEqual(response.status_code, 201)
        order = Encomenda.objects.get(pk=response.data["encomenda_id"])
        work = Trabalho.objects.get(pk=response.data["trabalho_id"])
        self.assertEqual(order.cliente, self.client_one)
        self.assertEqual(order.criada_por, self.client_one.utilizador)
        self.assertEqual(order.estado, "pendente")
        self.assertIsNone(order.data_aceitacao)
        self.assertEqual(work.estado, "pendente")
        self.assertEqual(work.natureza, "Prótese fixa")
        self.assertEqual(work.data_limite.isoformat(), "2027-01-10")
        self.assertEqual(work.data_proxima_consulta.isoformat(), "2027-01-15")
        self.assertEqual(work.observacoes, "[Urgente] Pedido de teste")
        self.assertEqual(
            list(TrabalhoMaterial.objects.filter(trabalho=work).values_list("material_id", flat=True)),
            [material.pk],
        )
        self.assertEqual(
            list(TrabalhoDente.objects.filter(trabalho=work).values_list("numero_dente", flat=True)),
            [11, 21],
        )
        self.assertFalse(EtapaTrabalho.objects.filter(trabalho=work).exists())
        self.assertTrue(
            Auditoria.objects.filter(
                trabalho=work,
                utilizador=self.client_one.utilizador,
                detalhes__acao="pedido_cliente_criado",
            ).exists()
        )
        self.assertTrue(
            Notificacao.objects.filter(
                utilizador=self.admin,
                trabalho=work,
                titulo="Novo pedido de cliente",
            ).exists()
        )
        self.api.force_authenticate(user=self.client_one.utilizador)
        client_works = self.api.get("/api/v1/trabalhos/")
        client_work = next(item for item in client_works.data if item["id"] == work.pk)
        self.assertEqual(client_work["estado"], "Em Avaliação")

        self.api.force_authenticate(user=self.admin)
        reception_response = self.api.get("/api/v1/encomendas/rececao/")
        self.assertEqual(reception_response.status_code, 200)
        reception_work = next(
            item
            for item in reception_response.data
            if item["id"] == order.pk
        )
        self.assertEqual(reception_work["tipo_trabalho"], "Coroa")
        self.assertEqual(reception_work["estado"], "Em Avaliação")
        self.assertEqual(reception_work["materiais"], ["Zircónia"])
        self.assertEqual(reception_work["dentes"], [11, 21])
        self.assertEqual(reception_work["data_limite"].isoformat(), "2027-01-10")
        self.assertEqual(reception_work["observacoes"], "[Urgente] Pedido de teste")

        self.api.force_authenticate(user=self.collaborator)
        collaborator_works = self.api.get("/api/v1/trabalhos/")
        self.assertNotIn(
            work.pk,
            {item["id"] for item in collaborator_works.data},
        )

    def test_reception_acceptance_starts_the_pending_client_work(self):
        self.create_template_stage("Acabamento", 1)
        self.api.force_authenticate(user=self.client_one.utilizador)
        create_response = self.api.post(
            "/api/v1/cliente/pedidos/",
            {
                "paciente_nome": "Paciente a aceitar",
                "tipo_trabalho_id": self.work_type.pk,
                "natureza": "Prótese fixa",
            },
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)
        order = Encomenda.objects.get(pk=create_response.data["encomenda_id"])
        work = Trabalho.objects.get(pk=create_response.data["trabalho_id"])

        self.api.force_authenticate(user=self.admin)
        accept_response = self.api.post(
            f"/api/v1/encomendas/rececao/{order.pk}/aceitar/"
        )

        self.assertEqual(accept_response.status_code, 200)
        order.refresh_from_db()
        work.refresh_from_db()
        self.assertEqual(order.estado, "aceite")
        self.assertEqual(order.aceite_por, self.admin)
        self.assertIsNotNone(order.data_aceitacao)
        self.assertEqual(work.estado, "em_progresso")
        stage = EtapaTrabalho.objects.get(trabalho=work)
        self.assertEqual(stage.nome, "Acabamento")
        self.assertEqual(stage.estado, "pendente")
        self.assertTrue(
            Notificacao.objects.filter(
                utilizador=self.client_one.utilizador,
                trabalho=work,
                titulo="Pedido aceite",
            ).exists()
        )
        self.assertEqual(
            self.api.post(
                f"/api/v1/encomendas/rececao/{order.pk}/aceitar/"
            ).status_code,
            400,
        )
        self.api.force_authenticate(user=self.collaborator)
        collaborator_works = self.api.get("/api/v1/trabalhos/")
        self.assertIn(
            work.pk,
            {item["id"] for item in collaborator_works.data},
        )

    def test_client_and_admin_can_exchange_scoped_messages(self):
        self.api.force_authenticate(user=self.client_one.utilizador)
        cross_client_message = self.api.post(
            "/api/v1/cliente/mensagens/",
            {
                "conteudo": "Mensagem fora da clínica",
                "trabalho_id": self.other_client_work.pk,
            },
            format="json",
        )
        self.assertEqual(cross_client_message.status_code, 404)

        send_response = self.api.post(
            "/api/v1/cliente/mensagens/",
            {"conteudo": "Podem atualizar o estado do pedido?"},
            format="json",
        )

        self.assertEqual(send_response.status_code, 201)
        message = Mensagem.objects.get(pk=send_response.data["id"])
        self.assertEqual(message.remetente, self.client_one.utilizador)
        self.assertEqual(message.destinatario, self.admin)
        self.assertTrue(
            Notificacao.objects.filter(
                utilizador=self.admin,
                mensagem=message,
                tipo="mensagem",
            ).exists()
        )

        self.api.force_authenticate(user=self.admin)
        admin_list = self.api.get("/api/v1/admin/mensagens/")
        self.assertEqual(admin_list.status_code, 200)
        self.assertEqual([item["id"] for item in admin_list.data], [message.pk])
        reply_response = self.api.post(
            "/api/v1/admin/mensagens/",
            {
                "destinatario_id": self.client_one.utilizador_id,
                "conteudo": "O pedido está em análise.",
            },
            format="json",
        )
        self.assertEqual(reply_response.status_code, 201)

        self.api.force_authenticate(user=self.client_one.utilizador)
        client_list = self.api.get("/api/v1/cliente/mensagens/")
        self.assertEqual(client_list.status_code, 200)
        self.assertEqual(len(client_list.data), 2)
        reply = next(item for item in client_list.data if item["id"] == reply_response.data["id"])
        read_response = self.api.post(
            f"/api/v1/cliente/mensagens/{reply['id']}/ler/"
        )
        self.assertEqual(read_response.status_code, 200)
        self.assertIsNotNone(read_response.data["lida_em"])

        self.api.force_authenticate(user=self.client_two.utilizador)
        self.assertEqual(len(self.api.get("/api/v1/cliente/mensagens/").data), 0)
        self.assertEqual(self.api.get("/api/v1/admin/mensagens/").status_code, 403)

    def test_collaborator_can_read_completed_work_history_only_when_involved(self):
        template = self.create_template_stage("Polimento", 1)
        stage = self.create_work_stage(
            self.completed_work,
            template,
            "Polimento",
            1,
            state="concluida",
        )
        now = django_timezone.now()
        RegistoEtapa.objects.create(
            etapa_trabalho=stage,
            colaborador_id=self.collaborator.pk,
            nome_etapa_snapshot="Polimento",
            resultado="concluido",
            data_inicio=now - timedelta(hours=2),
            data_fim=now - timedelta(hours=1),
        )
        self.api.force_authenticate(user=self.collaborator)

        completed_response = self.api.get("/api/v1/trabalhos/realizados/")
        detail_response = self.api.get(
            f"/api/v1/trabalhos/{self.completed_work.pk}/"
        )
        execution_response = self.api.get(
            f"/api/v1/trabalhos/{self.completed_work.pk}/execucao/"
        )
        unrelated_response = self.api.get(
            f"/api/v1/trabalhos/{self.review_work.pk}/"
        )

        self.assertEqual(completed_response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in completed_response.data],
            [self.completed_work.pk],
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(execution_response.status_code, 200)
        self.assertEqual(execution_response.data["historico"][0]["etapa"], "Polimento")
        self.assertEqual(unrelated_response.status_code, 404)
