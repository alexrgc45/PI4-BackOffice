import hashlib
import os
import secrets
import unicodedata
import uuid
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib.auth.hashers import make_password
from django.core.files.storage import default_storage
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import F, Max, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import generics, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import (
    Administrador,
    Auditoria,
    Cliente,
    Colaborador,
    Convite,
    EtapaTrabalho,
    Encomenda,
    Ficheiro,
    Mensagem,
    Material,
    Nota,
    TrabalhoMaterial,
    Notificacao,
    PermissaoColaborador,
    RegistoEtapa,
    RegistoUtilizador,
    TemplateEtapa,
    TentativaLogin,
    Trabalho,
    TrabalhoDente,
    TrabalhoDetalheView,
    TipoTrabalho,
    Utilizador,
    UtilizadorPendenteView,
)

from .permissions import (
    HasDelegatedPermission,
    HasLaboratoryProfile,
    IsAdministrator,
    IsClient,
    IsLaboratoryStaff,
)
from .roles import (
    ACEITAR_UTILIZADORES,
    ADMINISTRATOR,
    CLIENT,
    COLLABORATOR,
    CONFIGURAR_ETAPAS,
    CRIAR_TRABALHOS,
    GERIR_ADMINISTRADORES,
    GERIR_CLIENTES,
    GERIR_COLABORADORES,
    GERIR_NOTIFICACOES,
    GERIR_TRABALHOS,
    HISTORICO_EQUIPA,
    RECECAO_TRABALHOS,
    get_user_role,
    user_has_permission,
)
from .serializers import (
    AdminPasswordChangeSerializer,
    AdminAccessSerializer,
    AdminProfileSerializer,
    AdminClienteCreateSerializer,
    AdminColaboradorCreateSerializer,
    AdminColaboradorUpdateSerializer,
    CollaboratorInvitationAcceptSerializer,
    ClienteSerializer,
    ClienteDetailSerializer,
    ColaboradorSerializer,
    CurrentUserSerializer,
    EncomendaRececaoSerializer,
    EtapaExecucaoActionSerializer,
    ConteudoClienteVisibilitySerializer,
    ClientePedidoCreateSerializer,
    ClientePortalProfileSerializer,
    PortalMessageCreateSerializer,
    AdminPortalMessageCreateSerializer,
    PortalMessageSerializer,
    NotaExecucaoCreateSerializer,
    PermissaoColaboradorSerializer,
    AdminPermissionCollaboratorSerializer,
    TokenObtainSerializer,
    TrabalhoSerializer,
    TrabalhoDetalheViewSerializer,
    TrabalhoCreateSerializer,
    TrabalhoFicheiroUploadSerializer,
    NotificacaoSerializer,
    WorkReferenceClientSerializer,
    WorkReferenceCollaboratorSerializer,
    UtilizadorPendenteSerializer,
    UtilizadorPendenteViewSerializer,
    TemplateEtapaCreateSerializer,
    TemplateEtapaSerializer,
    TipoTrabalhoSerializer,
)

COLLABORATOR_HIDDEN_WORK_STATES = (
    "Em Avaliação",
    "pendente",
    "Concluído",
    "Entregue",
    "concluido",
    "cancelado",
)


def is_billing_stage(stage):
    normalized_name = (
        unicodedata.normalize("NFKD", stage.nome)
        .encode("ascii", "ignore")
        .decode("ascii")
        .casefold()
    )
    return "fatur" in normalized_name


def staff_work_queryset(user):
    queryset = Trabalho.objects.all()
    role = get_user_role(user)
    if role == COLLABORATOR:
        if user_has_permission(user, GERIR_TRABALHOS):
            return queryset
        return queryset.exclude(estado__in=COLLABORATOR_HIDDEN_WORK_STATES)
    if role == ADMINISTRATOR:
        return queryset
    return queryset.none()


class TokenObtainView(generics.GenericAPIView):
    permission_classes = (AllowAny,)
    serializer_class = TokenObtainSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


class CurrentUserView(APIView):
    def get(self, request):
        serializer = CurrentUserSerializer(request.user)
        return Response(serializer.data)


class ClientePortalProfileView(APIView):
    permission_classes = (IsClient,)

    def get_profile(self, user, lock=False):
        queryset = Cliente.objects.select_related("utilizador")
        if lock:
            queryset = queryset.select_for_update()
        return get_object_or_404(
            queryset,
            utilizador_id=user.pk,
            ativo=True,
        )

    def get(self, request):
        profile = self.get_profile(request.user)
        return Response(ClientePortalProfileSerializer(profile).data)

    def patch(self, request):
        try:
            with transaction.atomic():
                profile = self.get_profile(request.user, lock=True)
                serializer = ClientePortalProfileSerializer(
                    profile,
                    data=request.data,
                    partial=True,
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError(
                {"detail": "O NIF já está associado a outra clínica."}
            ) from exc

        return Response(serializer.data)


class ClientePortalCatalogView(APIView):
    permission_classes = (IsClient,)

    def get(self, request):
        return Response(
            {
                "tipos_trabalho": list(
                    TipoTrabalho.objects.filter(ativo=True)
                    .order_by("nome", "pk")
                    .values("id", "nome")
                ),
                "materiais": list(
                    Material.objects.filter(ativo=True)
                    .order_by("nome", "pk")
                    .values("id", "nome")
                ),
            }
        )


class ClientePedidoCreateView(APIView):
    permission_classes = (IsClient,)

    def post(self, request):
        serializer = ClientePedidoCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        now = timezone.now()

        with transaction.atomic():
            client = get_object_or_404(
                Cliente.objects.select_for_update(),
                utilizador_id=request.user.pk,
                ativo=True,
            )
            order = Encomenda.objects.create(
                cliente=client,
                criada_por=request.user,
                paciente_nome=data["paciente_nome"],
                paciente_idade=data.get("paciente_idade"),
                paciente_sexo=data.get("paciente_sexo", "outro"),
                estado="pendente",
                data_criacao=now,
                data_aceitacao=None,
            )
            observations = data.get("observacoes") or ""
            if data.get("prioridade") == "Urgente":
                observations = f"[Urgente] {observations}".strip()
            work = Trabalho.objects.create(
                encomenda=order,
                tipo_trabalho=data["tipo_trabalho"],
                natureza=data["natureza"],
                estado="pendente",
                cor=data.get("cor") or None,
                data_limite=data.get("data_limite"),
                data_proxima_consulta=data.get("data_proxima_consulta"),
                observacoes=observations or None,
                criado_em=now,
                atualizado_em=now,
            )
            for material in data.get("materiais", []):
                TrabalhoMaterial.objects.create(
                    trabalho=work,
                    material=material,
                    observacoes="",
                )
            for tooth_number in data.get("dentes", []):
                TrabalhoDente.objects.create(
                    trabalho=work,
                    numero_dente=tooth_number,
                )

            Auditoria.objects.create(
                utilizador=request.user,
                trabalho=work,
                origem="cliente_portal",
                entidade="trabalho",
                entidade_id=work.pk,
                acao="criar",
                detalhes={
                    "acao": "pedido_cliente_criado",
                    "estado": "Em Avaliação",
                },
                data_hora=now,
            )

            admin_ids = Administrador.objects.filter(
                utilizador__ativo=True
            ).values_list("utilizador_id", flat=True)
            for admin_id in admin_ids:
                Notificacao.objects.create(
                    utilizador_id=admin_id,
                    trabalho=work,
                    tipo="pedido_cliente",
                    titulo="Novo pedido de cliente",
                    conteudo=f"Pedido #{order.pk} aguarda análise.",
                    criada_em=now,
                )

        return Response(
            {
                "encomenda_id": order.pk,
                "trabalho_id": work.pk,
                "estado": order.estado,
            },
            status=201,
        )


class ClienteMensagensView(APIView):
    permission_classes = (IsClient,)

    def get(self, request):
        messages = Mensagem.objects.filter(
            Q(remetente_id=request.user.pk) | Q(destinatario_id=request.user.pk)
        ).select_related("remetente", "destinatario").order_by("enviada_em", "pk")
        return Response(PortalMessageSerializer(messages, many=True).data)

    def post(self, request):
        serializer = PortalMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        administrator = (
            Administrador.objects.select_related("utilizador")
            .filter(utilizador__ativo=True)
            .order_by("utilizador_id")
            .first()
        )
        if administrator is None:
            raise ValidationError(
                {"detail": "Não existe um administrador disponível para receber a mensagem."}
            )

        work = None
        work_id = data.get("trabalho_id")
        if work_id is not None:
            work = get_object_or_404(
                Trabalho.objects.filter(
                    encomenda__cliente__utilizador_id=request.user.pk
                ),
                pk=work_id,
            )

        now = timezone.now()
        with transaction.atomic():
            message = Mensagem.objects.create(
                remetente=request.user,
                destinatario=administrator.utilizador,
                trabalho=work,
                conteudo=data["conteudo"],
                enviada_em=now,
            )
            Notificacao.objects.create(
                utilizador=administrator.utilizador,
                trabalho=work,
                mensagem=message,
                tipo="mensagem",
                titulo="Nova mensagem de cliente",
                conteudo=data["conteudo"][:255],
                criada_em=now,
            )

        return Response(
            PortalMessageSerializer(message).data,
            status=201,
        )


class ClienteMensagemReadView(APIView):
    permission_classes = (IsClient,)

    def post(self, request, pk):
        with transaction.atomic():
            message = get_object_or_404(
                Mensagem.objects.select_for_update(),
                pk=pk,
                destinatario_id=request.user.pk,
            )
            if message.lida_em is None:
                message.lida_em = timezone.now()
                message.save(update_fields=("lida_em",))
        return Response(PortalMessageSerializer(message).data)


class AdminMensagensView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_NOTIFICACOES

    def get(self, request):
        client_user_ids = Cliente.objects.filter(
            utilizador__isnull=False,
        ).values_list("utilizador_id", flat=True)
        messages = Mensagem.objects.filter(
            Q(remetente_id__in=client_user_ids)
            | Q(destinatario_id__in=client_user_ids)
        ).select_related("remetente", "destinatario").order_by("enviada_em", "pk")
        return Response(PortalMessageSerializer(messages, many=True).data)

    def post(self, request):
        serializer = AdminPortalMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        client = get_object_or_404(
            Cliente.objects.select_related("utilizador"),
            utilizador_id=data["destinatario_id"],
            ativo=True,
        )
        work = None
        work_id = data.get("trabalho_id")
        if work_id is not None:
            work = get_object_or_404(
                Trabalho.objects.filter(encomenda__cliente=client),
                pk=work_id,
            )

        now = timezone.now()
        with transaction.atomic():
            message = Mensagem.objects.create(
                remetente=request.user,
                destinatario=client.utilizador,
                trabalho=work,
                conteudo=data["conteudo"],
                enviada_em=now,
            )
            Notificacao.objects.create(
                utilizador=client.utilizador,
                trabalho=work,
                mensagem=message,
                tipo="mensagem",
                titulo="Nova mensagem do laboratório",
                conteudo=data["conteudo"][:255],
                criada_em=now,
            )

        return Response(PortalMessageSerializer(message).data, status=201)


class AdminMensagemReadView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_NOTIFICACOES

    def post(self, request, pk):
        with transaction.atomic():
            message = get_object_or_404(
                Mensagem.objects.select_for_update(),
                pk=pk,
                destinatario_id=request.user.pk,
            )
            if message.lida_em is None:
                message.lida_em = timezone.now()
                message.save(update_fields=("lida_em",))
        return Response(PortalMessageSerializer(message).data)


class AdminProfileView(APIView):
    permission_classes = (IsAdministrator,)

    def get_profile(self, user, lock=False):
        queryset = Administrador.objects.select_related("utilizador")
        if lock:
            queryset = queryset.select_for_update()
        return get_object_or_404(queryset, utilizador_id=user.pk)

    def get(self, request):
        profile = self.get_profile(request.user)
        return Response(
            AdminProfileSerializer(profile, context={"request": request}).data
        )

    def patch(self, request):
        try:
            with transaction.atomic():
                profile = self.get_profile(request.user, lock=True)
                serializer = AdminProfileSerializer(
                    profile,
                    data=request.data,
                    partial=True,
                    context={"request": request},
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError(
                {"detail": "Este e-mail já está associado a outra conta."}
            ) from exc

        return Response(serializer.data)


class AdminAccessListView(generics.ListAPIView):
    serializer_class = AdminAccessSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_ADMINISTRADORES

    def get_queryset(self):
        return Administrador.objects.select_related("utilizador").order_by(
            "nome", "utilizador_id"
        )


class AdminPasswordChangeView(APIView):
    permission_classes = (IsAdministrator,)

    def post(self, request):
        with transaction.atomic():
            user = get_object_or_404(
                Utilizador.objects.select_for_update(),
                pk=request.user.pk,
                ativo=True,
            )
            serializer = AdminPasswordChangeSerializer(
                data=request.data,
                context={"user": user},
            )
            serializer.is_valid(raise_exception=True)
            user.password_hash = make_password(
                serializer.validated_data["new_password"]
            )
            user.atualizado_em = timezone.now()
            user.save(update_fields=("password_hash", "atualizado_em"))

        return Response({"detail": "Palavra-passe alterada com sucesso."})


class ClienteListView(generics.ListCreateAPIView):
    serializer_class = ClienteSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_codes_by_method = {
        "GET": (GERIR_CLIENTES, CRIAR_TRABALHOS),
        "POST": (GERIR_CLIENTES,),
    }

    def get_serializer_class(self):
        if self.request.method == "POST":
            return AdminClienteCreateSerializer
        if (
            self.request.method == "GET"
            and user_has_permission(self.request.user, CRIAR_TRABALHOS)
            and not user_has_permission(self.request.user, GERIR_CLIENTES)
        ):
            return WorkReferenceClientSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        return (
            Cliente.objects.select_related("utilizador")
            .prefetch_related("medicos_responsaveis")
            .order_by("nome", "pk")
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client = serializer.save()
        response_data = ClienteDetailSerializer(client).data
        return Response(response_data, status=201)


class ClienteDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_CLIENTES

    def get_queryset(self):
        return Cliente.objects.select_related("utilizador").prefetch_related(
            "medicos_responsaveis"
        )

    def get_serializer_class(self):
        if self.request.method in ("PATCH", "PUT"):
            return AdminClienteCreateSerializer
        return ClienteDetailSerializer


class ColaboradorListView(generics.ListAPIView):
    serializer_class = ColaboradorSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_codes_by_method = {
        "GET": (GERIR_COLABORADORES, GERIR_ADMINISTRADORES, CRIAR_TRABALHOS),
        "POST": (GERIR_COLABORADORES,),
    }

    def get_serializer_class(self):
        if self.request.method == "GET":
            if (
                user_has_permission(self.request.user, GERIR_ADMINISTRADORES)
                and not user_has_permission(self.request.user, GERIR_COLABORADORES)
            ):
                return AdminPermissionCollaboratorSerializer
            if (
                user_has_permission(self.request.user, CRIAR_TRABALHOS)
                and not user_has_permission(self.request.user, GERIR_COLABORADORES)
            ):
                return WorkReferenceCollaboratorSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        return Colaborador.objects.select_related("utilizador").prefetch_related(
            "permissoes"
        ).order_by("nome", "pk")

    def post(self, request):
        serializer = AdminColaboradorCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        now = timezone.now()
        token = secrets.token_urlsafe(32)

        with transaction.atomic():
            user = Utilizador.objects.create(
                email=data["email"],
                password_hash=make_password(None),
                ativo=data["ativo"],
                criado_em=now,
                atualizado_em=now,
            )
            collaborator = Colaborador.objects.create(
                utilizador=user,
                nome=data["nome"],
                telefone=data["telefone"],
                funcao_especialidade=data["funcao_especialidade"],
                ativo=data["ativo"],
            )
            for code in data["permissoes"]:
                PermissaoColaborador.objects.create(
                    colaborador=collaborator,
                    codigo=code,
                    concedida_por=request.user,
                )
            Convite.objects.create(
                email=user.email,
                token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
                perfil=COLLABORATOR,
                criado_por=request.user,
                criado_em=now,
                expira_em=now + timedelta(days=7),
                utilizador_criado=user,
            )

        response_data = dict(ColaboradorSerializer(collaborator).data)
        invite_path = reverse("core:collaborator_invitation")
        response_data["link_convite"] = request.build_absolute_uri(
            f"{invite_path}?{urlencode({'token': token})}"
        )
        response = Response(response_data, status=201)
        response["Cache-Control"] = "no-store"
        return response


class ColaboradorDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = AdminColaboradorUpdateSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_codes_by_method = {
        "GET": (GERIR_COLABORADORES, GERIR_ADMINISTRADORES),
        "PATCH": (GERIR_COLABORADORES, GERIR_ADMINISTRADORES),
        "PUT": (GERIR_COLABORADORES, GERIR_ADMINISTRADORES),
    }
    queryset = Colaborador.objects.select_related("utilizador").prefetch_related(
        "permissoes"
    )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["permission_only"] = (
            user_has_permission(self.request.user, GERIR_ADMINISTRADORES)
            and not user_has_permission(self.request.user, GERIR_COLABORADORES)
        )
        return context

    def update(self, request, *args, **kwargs):
        if (
            get_user_role(request.user) == COLLABORATOR
            and user_has_permission(request.user, GERIR_ADMINISTRADORES)
            and not user_has_permission(request.user, GERIR_COLABORADORES)
        ):
            allowed_fields = {"permissoes"}
            if set(request.data) - allowed_fields:
                raise PermissionDenied(
                    "Esta capacidade permite apenas alterar as permissões do colaborador."
                )
        return super().update(request, *args, **kwargs)


class CollaboratorInvitationView(APIView):
    permission_classes = (AllowAny,)

    def get_invitation(self, token, lock=False):
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        invitations = Convite.objects.select_related("utilizador_criado").filter(
            token_hash=token_hash,
            perfil=COLLABORATOR,
            utilizador_criado__isnull=False,
        )
        if lock:
            invitations = invitations.select_for_update()
        invitation = invitations.first()

        if (
            invitation is None
            or invitation.usado_em is not None
            or invitation.expira_em <= timezone.now()
            or not Colaborador.objects.filter(
                utilizador_id=invitation.utilizador_criado_id
            ).exists()
        ):
            raise ValidationError(
                {"token": "O convite é inválido, expirou ou já foi utilizado."}
            )
        return invitation

    def get(self, request):
        token = request.query_params.get("token", "")
        invitation = self.get_invitation(token)
        response = Response(
            {
                "email": invitation.email,
                "nome": invitation.utilizador_criado.colaborador.nome,
            }
        )
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        serializer = CollaboratorInvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            invitation = self.get_invitation(data["token"], lock=True)
            user = invitation.utilizador_criado
            user.password_hash = make_password(data["password"])
            user.atualizado_em = timezone.now()
            user.save(update_fields=("password_hash", "atualizado_em"))
            invitation.usado_em = timezone.now()
            invitation.save(update_fields=("usado_em",))

        return Response(
            {"detail": "Password definida. Já pode iniciar sessão."}
        )


class UtilizadorPendenteListView(generics.ListAPIView):
    serializer_class = UtilizadorPendenteSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = ACEITAR_UTILIZADORES

    def get_serializer_class(self):
        if connection.vendor == "postgresql":
            return UtilizadorPendenteViewSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if connection.vendor == "postgresql":
            return UtilizadorPendenteView.objects.order_by("criado_em", "pk")

        return (
            Utilizador.objects.filter(ativo=False)
            .filter(
                Q(
                    cliente__isnull=False,
                    cliente__ativo=False,
                    colaborador__isnull=True,
                )
                | Q(
                    cliente__isnull=True,
                    colaborador__isnull=False,
                    colaborador__ativo=False,
                )
            )
            .exclude(administrador__isnull=False)
            .select_related("cliente", "colaborador")
            .order_by("criado_em", "pk")
        )


def get_pending_user(pk):
    user = get_object_or_404(
        Utilizador.objects.select_for_update(),
        pk=pk,
        ativo=False,
    )
    if Administrador.objects.filter(utilizador_id=user.pk).exists():
        raise NotFound("A conta não está pendente de aprovação.")

    client = Cliente.objects.select_for_update().filter(
        utilizador_id=user.pk,
        ativo=False,
    ).first()
    collaborator = Colaborador.objects.select_for_update().filter(
        utilizador_id=user.pk,
        ativo=False,
    ).first()
    if (client is None) == (collaborator is None):
        raise NotFound("A conta não está pendente de aprovação.")
    if Cliente.objects.filter(utilizador_id=user.pk).exists() and client is None:
        raise NotFound("A conta não está pendente de aprovação.")
    if Colaborador.objects.filter(utilizador_id=user.pk).exists() and collaborator is None:
        raise NotFound("A conta não está pendente de aprovação.")
    return user, client or collaborator


class UtilizadorPendenteApproveView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = ACEITAR_UTILIZADORES

    def post(self, request, pk):
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_aprovar_utilizador_pendente(%s)",
                        [pk],
                    )
                    approved = cursor.fetchone()[0]
                if not approved:
                    raise NotFound("A conta não está pendente de aprovação.")
            else:
                user, profile = get_pending_user(pk)
                profile.ativo = True
                profile.save(update_fields=("ativo",))
                user.ativo = True
                user.atualizado_em = timezone.now()
                user.save(update_fields=("ativo", "atualizado_em"))

        return Response({"detail": "Conta aprovada com sucesso."})


class UtilizadorPendenteRejectView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = ACEITAR_UTILIZADORES

    def delete(self, request, pk):
        try:
            with transaction.atomic():
                if connection.vendor == "postgresql":
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT core_rejeitar_utilizador_pendente(%s)",
                            [pk],
                        )
                        rejected = cursor.fetchone()[0]
                    if not rejected:
                        raise NotFound("A conta não está pendente de aprovação.")
                else:
                    user, profile = get_pending_user(pk)
                    RegistoUtilizador.objects.filter(utilizador=user).delete()
                    TentativaLogin.objects.filter(utilizador=user).update(utilizador=None)
                    Auditoria.objects.filter(utilizador=user).update(utilizador=None)
                    Convite.objects.filter(utilizador_criado=user).update(
                        utilizador_criado=None
                    )
                    if isinstance(profile, Colaborador):
                        PermissaoColaborador.objects.filter(
                            colaborador=profile
                        ).delete()
                    profile.delete()
                    user.delete()
        except IntegrityError as exc:
            raise ValidationError(
                "A conta tem dados associados e não pode ser eliminada com segurança."
            ) from exc

        return Response(status=204)


class NotificacaoListView(generics.ListAPIView):
    serializer_class = NotificacaoSerializer
    permission_classes = (HasLaboratoryProfile,)

    def get_queryset(self):
        return Notificacao.objects.filter(
            utilizador_id=self.request.user.pk
        ).order_by("-criada_em", "-pk")


class NotificacaoMarkReadView(APIView):
    permission_classes = (HasLaboratoryProfile,)

    def post(self, request, pk):
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_marcar_notificacao_lida(%s, %s)",
                        [pk, request.user.pk],
                    )
                    marked = cursor.fetchone()[0]
                if not marked:
                    raise NotFound("Notificação não encontrada.")
                notification = Notificacao.objects.get(
                    pk=pk,
                    utilizador_id=request.user.pk,
                )
            else:
                notification = get_object_or_404(
                    Notificacao.objects.select_for_update(),
                    pk=pk,
                    utilizador_id=request.user.pk,
                )
                if notification.lida_em is None:
                    notification.lida_em = timezone.now()
                    notification.save(update_fields=("lida_em",))

        return Response(NotificacaoSerializer(notification).data)


class TipoTrabalhoListView(generics.ListAPIView):
    serializer_class = TipoTrabalhoSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_codes = (CRIAR_TRABALHOS, CONFIGURAR_ETAPAS)

    def get_queryset(self):
        return TipoTrabalho.objects.order_by("nome", "pk")


class TemplateEtapaListCreateView(generics.ListCreateAPIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = CONFIGURAR_ETAPAS

    def get_serializer_class(self):
        if self.request.method == "POST":
            return TemplateEtapaCreateSerializer
        return TemplateEtapaSerializer

    def get_queryset(self):
        return TemplateEtapa.objects.filter(
            tipo_trabalho_id=self.kwargs["tipo_trabalho_id"]
        ).order_by("ordem", "pk")

    def perform_create(self, serializer):
        with transaction.atomic():
            work_type = get_object_or_404(
                TipoTrabalho.objects.select_for_update(),
                pk=self.kwargs["tipo_trabalho_id"],
            )
            highest_order = TemplateEtapa.objects.filter(
                tipo_trabalho=work_type
            ).aggregate(highest_order=Max("ordem"))["highest_order"] or 0
            template = serializer.save(
                tipo_trabalho=work_type,
                ordem=highest_order + 1,
                ativa=True,
            )
            now = timezone.now()
            open_work_ids = list(
                Trabalho.objects.select_for_update()
                .filter(tipo_trabalho=work_type)
                .exclude(
                    estado__in=(
                        "concluido",
                        "cancelado",
                        "Concluído",
                        "Entregue",
                    )
                )
                .values_list("pk", flat=True)
            )
            for work_id in open_work_ids:
                EtapaTrabalho.objects.filter(
                    trabalho_id=work_id,
                    ordem__gte=template.ordem,
                ).update(ordem=F("ordem") + 1, atualizada_em=now)
                EtapaTrabalho.objects.create(
                    trabalho_id=work_id,
                    template_etapa=template,
                    nome=template.nome_etapa,
                    ordem=template.ordem,
                    estado="pendente",
                    ativa=template.ativa,
                    criada_em=now,
                    atualizada_em=now,
                )


class TemplateEtapaUpdateView(generics.UpdateAPIView):
    serializer_class = TemplateEtapaSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = CONFIGURAR_ETAPAS
    queryset = TemplateEtapa.objects.select_for_update()

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            template_type_id = TemplateEtapa.objects.filter(
                pk=kwargs["pk"]
            ).values_list("tipo_trabalho_id", flat=True).first()
            if template_type_id is not None:
                get_object_or_404(
                    TipoTrabalho.objects.select_for_update(),
                    pk=template_type_id,
                )
            return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        template = serializer.instance
        old_order = template.ordem
        new_order = serializer.validated_data.get("ordem", old_order)
        now = timezone.now()
        open_work_ids = list(
            Trabalho.objects.select_for_update()
            .filter(tipo_trabalho_id=template.tipo_trabalho_id)
            .exclude(
                estado__in=("concluido", "cancelado", "Concluído", "Entregue")
            )
            .values_list("pk", flat=True)
        )

        if new_order < old_order:
            EtapaTrabalho.objects.filter(
                trabalho_id__in=open_work_ids,
                ordem__gte=new_order,
                ordem__lt=old_order,
            ).update(ordem=F("ordem") + 1, atualizada_em=now)
            TemplateEtapa.objects.filter(
                tipo_trabalho_id=template.tipo_trabalho_id,
                ordem__gte=new_order,
                ordem__lt=old_order,
            ).exclude(pk=template.pk).update(ordem=F("ordem") + 1)
        elif new_order > old_order:
            EtapaTrabalho.objects.filter(
                trabalho_id__in=open_work_ids,
                ordem__gt=old_order,
                ordem__lte=new_order,
            ).update(ordem=F("ordem") - 1, atualizada_em=now)
            TemplateEtapa.objects.filter(
                tipo_trabalho_id=template.tipo_trabalho_id,
                ordem__gt=old_order,
                ordem__lte=new_order,
            ).exclude(pk=template.pk).update(ordem=F("ordem") - 1)

        updated_template = serializer.save()
        stage_updates = {}
        if "nome_etapa" in serializer.validated_data:
            stage_updates["nome"] = updated_template.nome_etapa
        if "ordem" in serializer.validated_data:
            stage_updates["ordem"] = updated_template.ordem
        if "ativa" in serializer.validated_data:
            stage_updates["ativa"] = updated_template.ativa
        if stage_updates:
            stage_updates["atualizada_em"] = now
            EtapaTrabalho.objects.filter(
                template_etapa=updated_template,
                trabalho_id__in=open_work_ids,
            ).update(**stage_updates)


class TrabalhoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TrabalhoSerializer
    permission_classes = (HasLaboratoryProfile,)

    def get_serializer_class(self):
        if connection.vendor == "postgresql":
            return TrabalhoDetalheViewSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        user = self.request.user
        role = get_user_role(user)
        if connection.vendor == "postgresql":
            queryset = TrabalhoDetalheView.objects.all()
            if role == ADMINISTRATOR:
                return queryset.order_by("-criado_em")
            if role == COLLABORATOR:
                if user_has_permission(user, GERIR_TRABALHOS):
                    return queryset.order_by("-criado_em")
                visible_works = queryset.exclude(
                    estado__in=COLLABORATOR_HIDDEN_WORK_STATES
                )
                if self.action == "retrieve":
                    completed_work_ids = RegistoEtapa.objects.filter(
                        colaborador_id=user.pk
                    ).values_list("etapa_trabalho__trabalho_id", flat=True)
                    visible_works = queryset.filter(
                        Q(pk__in=visible_works.values_list("pk", flat=True))
                        | Q(pk__in=completed_work_ids)
                    )
                return visible_works.order_by("-criado_em")
            if role == CLIENT:
                return queryset.filter(
                    cliente_utilizador_id=user.pk
                ).order_by("-criado_em")
            return queryset.none()

        queryset = Trabalho.objects.select_related(
            "encomenda",
            "encomenda__cliente",
            "tipo_trabalho",
        ).prefetch_related("trabalhomaterial_set__material")

        if role == ADMINISTRATOR:
            return queryset.order_by("-criado_em")
        if role == COLLABORATOR:
            if user_has_permission(user, GERIR_TRABALHOS):
                return queryset.order_by("-criado_em")
            visible_works = queryset.exclude(
                estado__in=COLLABORATOR_HIDDEN_WORK_STATES
            )
            if self.action == "retrieve":
                completed_work_ids = RegistoEtapa.objects.filter(
                    colaborador_id=user.pk
                ).values_list("etapa_trabalho__trabalho_id", flat=True)
                visible_works = queryset.filter(
                    Q(pk__in=visible_works.values_list("pk", flat=True))
                    | Q(pk__in=completed_work_ids)
                )
            return visible_works.order_by("-criado_em")
        if role == CLIENT:
            return queryset.filter(
                encomenda__cliente__utilizador_id=user.pk
            ).order_by("-criado_em")
        return queryset.none()


class TrabalhoRealizadosView(APIView):
    permission_classes = (IsLaboratoryStaff,)
    completed_states = ("concluido", "Concluído", "Entregue")

    def get(self, request):
        if get_user_role(request.user) == COLLABORATOR:
            if user_has_permission(request.user, HISTORICO_EQUIPA):
                work_filter = {"estado__in": self.completed_states}
            else:
                work_ids = RegistoEtapa.objects.filter(
                    colaborador_id=request.user.pk,
                    etapa_trabalho__trabalho__estado__in=self.completed_states,
                ).values_list("etapa_trabalho__trabalho_id", flat=True)
                work_filter = {"pk__in": work_ids}
        else:
            work_filter = {"estado__in": self.completed_states}

        if connection.vendor == "postgresql":
            works = TrabalhoDetalheView.objects.filter(**work_filter).order_by(
                "-criado_em"
            )
            serializer = TrabalhoDetalheViewSerializer(works, many=True)
        else:
            works = (
                Trabalho.objects.filter(**work_filter)
                .select_related("encomenda", "encomenda__cliente", "tipo_trabalho")
                .prefetch_related("trabalhomaterial_set__material")
                .order_by("-criado_em")
            )
            serializer = TrabalhoSerializer(works, many=True)
        return Response(serializer.data)


class TrabalhoReabrirView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_TRABALHOS
    completed_states = ("concluido", "Concluído", "Entregue")

    def post(self, request, pk):
        now = timezone.now()
        with transaction.atomic():
            work = get_object_or_404(
                Trabalho.objects.select_for_update(),
                pk=pk,
            )
            if work.estado not in self.completed_states:
                raise ValidationError(
                    {"detail": "Só é possível reabrir trabalhos concluídos ou entregues."}
                )

            next_order = (
                EtapaTrabalho.objects.filter(trabalho=work).aggregate(
                    highest_order=Max("ordem")
                )["highest_order"]
                or 0
            ) + 1
            stage = EtapaTrabalho.objects.create(
                trabalho=work,
                template_etapa=None,
                nome="Reparação / manutenção",
                ordem=next_order,
                estado="pendente",
                ativa=True,
                criada_em=now,
                atualizada_em=now,
            )
            previous_state = work.estado
            work.estado = "em_progresso"
            work.data_finalizacao = None
            work.justificacao_standby = None
            work.atualizado_em = now
            work.save(
                update_fields=(
                    "estado",
                    "data_finalizacao",
                    "justificacao_standby",
                    "atualizado_em",
                )
            )
            Auditoria.objects.create(
                utilizador=request.user,
                trabalho=work,
                origem="backoffice",
                entidade="trabalho",
                entidade_id=work.pk,
                acao="atualizar",
                detalhes={
                    "acao": "trabalho_reaberto_reparacao",
                    "estado_anterior": previous_state,
                    "estado_novo": work.estado,
                    "etapa": stage.nome,
                },
                data_hora=now,
            )

        return Response(
            {
                "trabalho_id": work.pk,
                "etapa_id": stage.pk,
                "estado": "Em Processamento",
            }
        )


class TrabalhoConcluirView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_TRABALHOS
    completed_states = ("concluido", "Concluído", "Entregue")

    def post(self, request, pk):
        now = timezone.now()
        with transaction.atomic():
            work = get_object_or_404(
                Trabalho.objects.select_for_update(),
                pk=pk,
            )
            if work.estado in self.completed_states:
                return Response(
                    {"trabalho_id": work.pk, "estado": "Concluído"},
                )

            stages = list(
                EtapaTrabalho.objects.select_for_update()
                .filter(trabalho=work)
                .order_by("ordem", "pk")
            )
            if not any(
                is_billing_stage(stage) and stage.estado == "concluida"
                for stage in stages
            ):
                raise ValidationError(
                    {"detail": "Conclui a etapa Faturação antes de concluir o trabalho."}
                )
            if any(
                stage.ativa and stage.estado != "concluida"
                for stage in stages
            ):
                raise ValidationError(
                    {"detail": "Conclui todas as etapas ativas antes de concluir o trabalho."}
                )

            previous_state = work.estado
            work.estado = "concluido"
            work.justificacao_standby = None
            work.data_finalizacao = now
            work.atualizado_em = now
            work.save(
                update_fields=(
                    "estado",
                    "justificacao_standby",
                    "data_finalizacao",
                    "atualizado_em",
                )
            )
            Auditoria.objects.create(
                utilizador=request.user,
                trabalho=work,
                origem="backoffice",
                entidade="trabalho",
                entidade_id=work.pk,
                acao="atualizar",
                detalhes={
                    "acao": "trabalho_concluido",
                    "estado_anterior": previous_state,
                    "estado_novo": work.estado,
                    "etapa": "Faturação",
                },
                data_hora=now,
            )

        return Response(
            {
                "trabalho_id": work.pk,
                "estado": "Concluído",
                "detail": "Trabalho concluído.",
            }
        )


class TrabalhoExecucaoView(APIView):
    permission_classes = (IsLaboratoryStaff,)
    activity_states = {
        "pendente": "Por Iniciar",
        "em_progresso": "Em Processamento",
        "concluida": "Concluída",
        "standby": "Standby",
    }

    def get_current_stage(self, stages):
        active_stage = next(
            (
                stage
                for stage in stages
                if stage.ativa and stage.estado in ("em_progresso", "standby")
            ),
            None,
        )
        return active_stage

    def serialize_stage(self, stage, latest_records, active_records):
        record = active_records.get(stage.pk) or latest_records.get(stage.pk)
        responsible = None
        if stage.estado in ("em_progresso", "standby") and record is not None:
            responsible = record.encaminhado_para or record.colaborador
        return {
            "id": stage.pk,
            "nome": stage.nome,
            "ordem": stage.ordem,
            "estado": stage.estado,
            "ativa": stage.ativa,
            "responsavel_id": responsible.pk if responsible else None,
            "responsavel": responsible.nome if responsible else None,
        }

    def serialize_activity(self, encomenda, audits, notes, files):
        actor_ids = {
            audit.utilizador_id for audit in audits if audit.utilizador_id is not None
        }
        actor_ids.update(
            note.autor_id for note in notes if note.autor_id is not None
        )
        actor_ids.update(
            file_record.enviado_por_id
            for file_record in files
            if file_record.enviado_por_id is not None
        )
        acceptance_actor_id = encomenda.aceite_por_id or encomenda.criada_por_id
        if acceptance_actor_id:
            actor_ids.add(acceptance_actor_id)

        actor_emails = dict(
            Utilizador.objects.filter(pk__in=actor_ids).values_list("pk", "email")
        )
        collaborator_names = dict(
            Colaborador.objects.filter(utilizador_id__in=actor_ids).values_list(
                "utilizador_id",
                "nome",
            )
        )
        administrator_names = dict(
            Administrador.objects.filter(utilizador_id__in=actor_ids).values_list(
                "utilizador_id",
                "nome",
            )
        )

        def actor_name(user_id):
            if user_id is None:
                return "Sistema"
            return (
                collaborator_names.get(user_id)
                or administrator_names.get(user_id)
                or actor_emails.get(user_id)
                or "Utilizador"
            )

        events = []
        if encomenda.data_aceitacao:
            acceptance_actor = encomenda.aceite_por_id or encomenda.criada_por_id
            events.append(
                {
                    "id": f"aceite-{encomenda.pk}",
                    "tipo": "trabalho",
                    "titulo": "Trabalho aceite",
                    "detalhe": "",
                    "autor": actor_name(acceptance_actor),
                    "data_hora": encomenda.data_aceitacao,
                }
            )

        for audit in audits:
            details = audit.detalhes if isinstance(audit.detalhes, dict) else {}
            action = details.get("acao")
            title = {
                "pedido_cliente_criado": "Pedido enviado pelo cliente",
                "assumir": "Etapa assumida",
                "atribuir": "Etapa atribuída e iniciada",
                "atribuir_seguinte": "Etapa atribuída e iniciada",
                "retomar": "Etapa retomada",
                "standby": "Etapa em standby",
                "cancelar": "Etapa reaberta",
                "trabalho_reaberto_reparacao": "Trabalho reaberto para reparação/manutenção",
                "concluir": (
                    "Etapa concluída · próxima etapa indicada"
                    if details.get("etapa_seguinte_id")
                    else "Etapa concluída"
                ),
                "trabalho_concluido": "Trabalho concluído após faturação",
            }.get(action)
            detail_parts = []

            if action == "pedido_cliente_criado":
                detail_parts.append("Estado: Em Avaliação")
            elif action == "trabalho_reaberto_reparacao":
                if details.get("etapa"):
                    detail_parts.append(f"Etapa criada: {details['etapa']}")
            elif audit.entidade == "etapa_trabalho":
                previous_state = details.get("estado_anterior")
                new_state = details.get("estado_novo")
                if previous_state or new_state:
                    detail_parts.append(
                        " → ".join(
                            self.activity_states.get(state, state)
                            for state in (previous_state, new_state)
                            if state
                        )
                    )
                if details.get("etapa"):
                    detail_parts.append(str(details["etapa"]))
                assignee_id = details.get("colaborador_id")
                if assignee_id:
                    detail_parts.append(f"Responsável: {actor_name(assignee_id)}")
                if details.get("justificacao"):
                    detail_parts.append(str(details["justificacao"]))
                title = title or "Etapa atualizada"
            elif action == "visibilidade":
                content_type = details.get("tipo_conteudo")
                is_note = content_type == "nota"
                content_name = "Nota" if is_note else "Ficheiro"
                shared = details.get("visivel_cliente")
                if shared:
                    title = (
                        "Nota partilhada com o cliente"
                        if is_note
                        else "Ficheiro partilhado com o cliente"
                    )
                else:
                    title = (
                        "Partilha da nota removida"
                        if is_note
                        else "Partilha do ficheiro removida"
                    )
                previous_visibility = (
                    "Partilhada com o cliente"
                    if details.get("visivel_cliente_anterior")
                    else "Interna"
                )
                new_visibility = (
                    "Partilhada com o cliente" if shared else "Interna"
                )
                detail_parts.extend(
                    (str(details.get("nome") or content_name),
                     f"{previous_visibility} → {new_visibility}")
                )
            elif action == "eliminar" and audit.entidade == "ficheiro":
                title = "Ficheiro eliminado"
                if details.get("nome"):
                    detail_parts.append(str(details["nome"]))
                detail_parts.append(
                    "Partilhado com o cliente"
                    if details.get("visivel_cliente")
                    else "Interno"
                )
            else:
                title = title or "Atividade registada"
                if details.get("nome"):
                    detail_parts.append(str(details["nome"]))

            events.append(
                {
                    "id": f"auditoria-{audit.pk}",
                    "tipo": audit.entidade,
                    "titulo": title,
                    "detalhe": " · ".join(detail_parts),
                    "autor": actor_name(audit.utilizador_id),
                    "data_hora": audit.data_hora,
                }
            )

        events.extend(
            {
                "id": f"nota-{note.pk}",
                "tipo": "nota",
                "titulo": "Nota adicionada",
                "detalhe": (
                    "Partilhada com o cliente"
                    if note.visivel_cliente
                    else "Interna"
                ),
                "autor": actor_name(note.autor_id),
                "data_hora": note.criada_em,
            }
            for note in notes
        )
        events.extend(
            {
                "id": f"ficheiro-{file_record.pk}",
                "tipo": "ficheiro",
                "titulo": "Ficheiro carregado",
                "detalhe": " · ".join(
                    part
                    for part in (
                        file_record.nome_original,
                        (
                            "Partilhado com o cliente"
                            if file_record.visivel_cliente
                            else "Interno"
                        ),
                    )
                    if part
                ),
                "autor": actor_name(file_record.enviado_por_id),
                "data_hora": file_record.enviado_em,
            }
            for file_record in files
        )
        events.sort(key=lambda event: event["data_hora"])
        return events

    def get(self, request, pk):
        queryset = staff_work_queryset(request.user)
        if get_user_role(request.user) == COLLABORATOR:
            completed_work_ids = RegistoEtapa.objects.filter(
                colaborador_id=request.user.pk
            ).values_list("etapa_trabalho__trabalho_id", flat=True)
            queryset = Trabalho.objects.filter(
                Q(pk__in=queryset.values_list("pk", flat=True))
                | Q(pk__in=completed_work_ids)
            )
        trabalho = get_object_or_404(queryset, pk=pk)
        etapas = list(
            EtapaTrabalho.objects.filter(trabalho=trabalho).order_by("ordem", "pk")
        )
        registos = list(
            RegistoEtapa.objects.filter(etapa_trabalho__trabalho=trabalho)
            .select_related("colaborador", "encaminhado_para", "etapa_trabalho")
            .order_by("data_inicio", "pk")
        )
        latest_records = {}
        active_records = {}
        for registo in registos:
            latest_records[registo.etapa_trabalho_id] = registo
            if registo.data_fim is None:
                active_records[registo.etapa_trabalho_id] = registo

        etapa_atual = self.get_current_stage(etapas)
        etapas_data = [
            self.serialize_stage(stage, latest_records, active_records)
            for stage in etapas
        ]
        used_template_ids = EtapaTrabalho.objects.filter(
            trabalho=trabalho,
            template_etapa__isnull=False,
        ).values_list("template_etapa_id", flat=True)
        available_templates = TemplateEtapa.objects.filter(
            tipo_trabalho_id=trabalho.tipo_trabalho_id,
            ativa=True,
        ).exclude(pk__in=used_template_ids).order_by("ordem", "pk")
        notas = list(
            Nota.objects.filter(trabalho=trabalho)
            .select_related("autor")
            .order_by("-criada_em", "-pk")
        )
        ficheiros = list(
            Ficheiro.objects.filter(trabalho=trabalho)
            .select_related("enviado_por")
            .order_by("-enviado_em", "-pk")
        )
        encomenda = Encomenda.objects.select_related(
            "aceite_por",
            "criada_por",
        ).get(pk=trabalho.encomenda_id)
        auditorias = list(
            Auditoria.objects.filter(trabalho=trabalho)
            .select_related("utilizador")
            .order_by("data_hora", "pk")
        )
        return Response(
            {
                "estado_trabalho": trabalho.estado,
                "etapa_atual": (
                    self.serialize_stage(etapa_atual, latest_records, active_records)
                    if etapa_atual is not None
                    else None
                ),
                "etapas": etapas_data,
                "etapas_modelo_disponiveis": [
                    {
                        "id": template.pk,
                        "nome": template.nome_etapa,
                        "ordem": template.ordem,
                    }
                    for template in available_templates
                ],
                "colaboradores": [
                    {"id": colaborador.pk, "nome": colaborador.nome}
                    for colaborador in Colaborador.objects.filter(
                        ativo=True,
                        utilizador__ativo=True,
                    ).order_by("nome", "pk")
                ],
                "historico": [
                    {
                        "etapa": registo.nome_etapa_snapshot,
                        "resultado": {
                            "concluido": "Concluída",
                            "standby": "Standby",
                            "encaminhado": "Atribuída",
                            "rejeitado": "Cancelada — etapa reaberta",
                        }.get(registo.resultado, registo.resultado),
                        "colaborador": (
                            registo.encaminhado_para or registo.colaborador
                        ).nome,
                        "iniciada_em": registo.data_inicio,
                        "terminada_em": registo.data_fim,
                        "justificacao": registo.justificacao_standby,
                    }
                    for registo in reversed(registos)
                ],
                "atividade": self.serialize_activity(
                    encomenda,
                    auditorias,
                    notas,
                    ficheiros,
                ),
                "notas": [
                    {
                        "id": nota.pk,
                        "conteudo": nota.conteudo,
                        "autor": nota.autor.email,
                        "visivel_cliente": nota.visivel_cliente,
                        "criada_em": nota.criada_em,
                    }
                    for nota in notas
                ],
                "ficheiros": [
                    {
                        "id": ficheiro.pk,
                        "nome": ficheiro.nome_original,
                        "categoria": ficheiro.categoria,
                        "tipo_mime": ficheiro.tipo_mime,
                        "tamanho_bytes": ficheiro.tamanho_bytes,
                        "enviado_em": ficheiro.enviado_em,
                        "autor": ficheiro.enviado_por.email,
                        "visivel_cliente": ficheiro.visivel_cliente,
                        "url": (
                            f"/api/v1/trabalhos/{trabalho.pk}/"
                            f"ficheiros/{ficheiro.pk}/download/"
                        ),
                    }
                    for ficheiro in ficheiros
                ],
            }
        )

    def post(self, request, pk):
        trabalho = get_object_or_404(staff_work_queryset(request.user), pk=pk)
        serializer = NotaExecucaoCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        visivel_cliente = serializer.validated_data["visivel_cliente"]
        if connection.vendor == "postgresql":
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_criar_nota_interna(%s, %s, %s)",
                        [
                            trabalho.pk,
                            request.user.pk,
                            serializer.validated_data["conteudo"],
                        ],
                    )
                    note_id = cursor.fetchone()[0]
                if visivel_cliente:
                    Nota.objects.filter(pk=note_id).update(
                        visivel_cliente=True,
                        atualizada_em=timezone.now(),
                    )
                nota = Nota.objects.get(pk=note_id)
        else:
            now = timezone.now()
            nota = Nota.objects.create(
                trabalho=trabalho,
                autor=request.user,
                conteudo=serializer.validated_data["conteudo"],
                visivel_cliente=visivel_cliente,
                criada_em=now,
                atualizada_em=now,
            )
        return Response(
            {
                "id": nota.pk,
                "conteudo": nota.conteudo,
                "autor": request.user.email,
                "visivel_cliente": nota.visivel_cliente,
                "criada_em": nota.criada_em,
            },
            status=201,
        )


class TrabalhoConteudoClienteView(APIView):
    permission_classes = (HasLaboratoryProfile,)

    def get(self, request, pk):
        if get_user_role(request.user) == CLIENT:
            work_queryset = Trabalho.objects.filter(
                encomenda__cliente__utilizador_id=request.user.pk,
            )
        else:
            work_queryset = staff_work_queryset(request.user)
        trabalho = get_object_or_404(work_queryset, pk=pk)

        notas = (
            Nota.objects.filter(trabalho=trabalho, visivel_cliente=True)
            .select_related("autor")
            .order_by("-criada_em", "-pk")
        )
        ficheiros = (
            Ficheiro.objects.filter(trabalho=trabalho, visivel_cliente=True)
            .select_related("enviado_por")
            .order_by("-enviado_em", "-pk")
        )
        return Response(
            {
                "notas": [
                    {
                        "id": nota.pk,
                        "conteudo": nota.conteudo,
                        "autor": nota.autor.email,
                        "criada_em": nota.criada_em,
                    }
                    for nota in notas
                ],
                "ficheiros": [
                    {
                        "id": ficheiro.pk,
                        "nome": ficheiro.nome_original,
                        "categoria": ficheiro.categoria,
                        "tipo_mime": ficheiro.tipo_mime,
                        "tamanho_bytes": ficheiro.tamanho_bytes,
                        "enviado_em": ficheiro.enviado_em,
                        "autor": ficheiro.enviado_por.email,
                        "url": (
                            f"/api/v1/trabalhos/{trabalho.pk}/"
                            f"ficheiros/{ficheiro.pk}/download/"
                        ),
                    }
                    for ficheiro in ficheiros
                ],
            }
        )


class TrabalhoConteudoVisibilidadeView(APIView):
    permission_classes = (IsLaboratoryStaff,)

    def patch(self, request, pk, tipo, item_id):
        trabalho = get_object_or_404(staff_work_queryset(request.user), pk=pk)
        serializer = ConteudoClienteVisibilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        models = {"nota": Nota, "ficheiro": Ficheiro}
        model = models.get(tipo)
        if model is None:
            raise NotFound("O tipo de conteúdo não existe.")
        conteudo = get_object_or_404(model, pk=item_id, trabalho=trabalho)
        previous_visibility = conteudo.visivel_cliente
        new_visibility = serializer.validated_data["visivel_cliente"]
        conteudo.visivel_cliente = new_visibility
        update_fields = ["visivel_cliente"]
        now = timezone.now()
        if isinstance(conteudo, Nota):
            conteudo.atualizada_em = now
            update_fields.append("atualizada_em")
        with transaction.atomic():
            conteudo.save(update_fields=update_fields)
            if previous_visibility != new_visibility:
                Auditoria.objects.create(
                    utilizador=request.user,
                    trabalho=trabalho,
                    origem="backoffice",
                    entidade=tipo,
                    entidade_id=conteudo.pk,
                    acao="atualizar",
                    detalhes={
                        "acao": "visibilidade",
                        "tipo_conteudo": tipo,
                        "nome": (
                            conteudo.nome_original
                            if isinstance(conteudo, Ficheiro)
                            else None
                        ),
                        "visivel_cliente_anterior": previous_visibility,
                        "visivel_cliente": new_visibility,
                    },
                    data_hora=now,
                )
        return Response(
            {
                "id": conteudo.pk,
                "tipo": tipo,
                "visivel_cliente": conteudo.visivel_cliente,
            }
        )


class TrabalhoExecucaoEtapaView(APIView):
    permission_classes = (IsLaboratoryStaff,)

    def get_active_record(self, stage):
        return (
            RegistoEtapa.objects.select_for_update()
            .filter(etapa_trabalho=stage, data_fim__isnull=True)
            .order_by("-data_inicio", "-pk")
            .first()
        )

    def get_latest_record(self, stage):
        return (
            RegistoEtapa.objects.select_for_update()
            .filter(etapa_trabalho=stage)
            .order_by("-data_inicio", "-pk")
            .first()
        )

    def get_collaborator(self, collaborator_id):
        return get_object_or_404(
            Colaborador.objects.select_related("utilizador").filter(
                ativo=True,
                utilizador__ativo=True,
            ),
            pk=collaborator_id,
        )

    def record_audit(self, request, work, stage, action, previous_state, now, details=None):
        audit_details = {
            "acao": action,
            "etapa": stage.nome,
            "estado_anterior": previous_state,
            "estado_novo": stage.estado,
        }
        if details:
            audit_details.update(details)
        Auditoria.objects.create(
            utilizador=request.user,
            trabalho=work,
            origem="backoffice",
            entidade="etapa_trabalho",
            entidade_id=stage.pk,
            acao="atualizar",
            detalhes=audit_details,
            data_hora=now,
        )

    def assign_stage(
        self,
        work,
        stage,
        collaborator,
        request,
        now,
        action,
        previous_state=None,
    ):
        previous_state = previous_state or stage.estado
        stage.estado = "em_progresso"
        stage.atualizada_em = now
        stage.save(update_fields=("estado", "atualizada_em"))
        RegistoEtapa.objects.create(
            etapa_trabalho=stage,
            colaborador=collaborator,
            nome_etapa_snapshot=stage.nome,
            resultado="encaminhado",
            data_inicio=now,
        )
        work.estado = "em_progresso"
        work.justificacao_standby = None
        work.data_finalizacao = None
        work.atualizado_em = now
        work.save(
            update_fields=(
                "estado",
                "justificacao_standby",
                "data_finalizacao",
                "atualizado_em",
            )
        )
        self.record_audit(
            request,
            work,
            stage,
            action,
            previous_state,
            now,
            {"colaborador_id": collaborator.pk},
        )

    def sync_work_state(self, work, stages, now, standby_justification=None):
        active_stages = [stage for stage in stages if stage.ativa]
        if any(stage.estado == "em_progresso" for stage in active_stages):
            work.estado = "em_progresso"
            work.justificacao_standby = None
            work.data_finalizacao = None
        elif any(stage.estado == "standby" for stage in active_stages):
            work.estado = "standby"
            work.justificacao_standby = (
                standby_justification or work.justificacao_standby
            )
            work.data_finalizacao = None
        elif any(stage.estado == "pendente" for stage in active_stages):
            work.estado = "em_progresso"
            work.justificacao_standby = None
            work.data_finalizacao = None
        elif any(stage.ativa and is_billing_stage(stage) for stage in stages):
            work.estado = "em_progresso"
            work.justificacao_standby = None
            work.data_finalizacao = None
        else:
            work.estado = "concluido"
            work.justificacao_standby = None
            work.data_finalizacao = now
        work.atualizado_em = now
        work.save(
            update_fields=(
                "estado",
                "justificacao_standby",
                "data_finalizacao",
                "atualizado_em",
            )
        )

    def check_assignment(self, request, stage, active_record, latest_record):
        if user_has_permission(request.user, GERIR_TRABALHOS):
            return
        assignment = active_record
        if stage.estado == "standby":
            assignment = latest_record
        responsible_id = (
            (assignment.encaminhado_para_id or assignment.colaborador_id)
            if assignment is not None
            else None
        )
        if responsible_id != request.user.pk:
            raise PermissionDenied("Só o colaborador responsável pode atualizar esta etapa.")

    def post(self, request, pk):
        serializer = EtapaExecucaoActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        action = data["acao"]

        with transaction.atomic():
            work = get_object_or_404(
                staff_work_queryset(request.user).select_for_update(),
                pk=pk,
            )
            stages = list(
                EtapaTrabalho.objects.select_for_update()
                .filter(trabalho=work)
                .order_by("ordem", "pk")
            )
            now = timezone.now()
            stage = None
            if action in ("atribuir", "assumir") and data.get("etapa_nome"):
                if not user_has_permission(request.user, GERIR_TRABALHOS):
                    raise PermissionDenied(
                        "Só quem pode gerir trabalhos pode criar uma etapa."
                    )
                stage = EtapaTrabalho.objects.create(
                    trabalho=work,
                    nome=data["etapa_nome"],
                    ordem=max((item.ordem for item in stages), default=0) + 1,
                    estado="pendente",
                    ativa=True,
                    criada_em=now,
                    atualizada_em=now,
                )
                stages.append(stage)
            elif action in ("atribuir", "assumir") and data.get("template_etapa_id"):
                template = get_object_or_404(
                    TemplateEtapa.objects.select_for_update(),
                    pk=data["template_etapa_id"],
                    tipo_trabalho_id=work.tipo_trabalho_id,
                    ativa=True,
                )
                stage = next(
                    (
                        item
                        for item in stages
                        if item.template_etapa_id == template.pk
                    ),
                    None,
                )
                if stage is None:
                    stage = EtapaTrabalho.objects.create(
                        trabalho=work,
                        template_etapa=template,
                        nome=template.nome_etapa,
                        ordem=max((item.ordem for item in stages), default=0) + 1,
                        estado="pendente",
                        ativa=True,
                        criada_em=now,
                        atualizada_em=now,
                    )
                    stages.append(stage)
            elif data.get("etapa_id"):
                stage = next(
                    (item for item in stages if item.pk == data["etapa_id"]),
                    None,
                )
            if stage is None or not stage.ativa:
                raise ValidationError({"etapa_id": "A etapa não está disponível."})

            if action in ("atribuir", "assumir") and any(
                item.pk != stage.pk
                and item.ativa
                and item.estado in ("em_progresso", "standby")
                for item in stages
            ):
                raise ValidationError(
                    {"etapa_id": "Conclui ou retoma a etapa ativa antes de iniciar outra."}
                )

            active_record = self.get_active_record(stage)
            latest_record = self.get_latest_record(stage)

            if action in ("atribuir", "assumir"):
                if stage.estado != "pendente":
                    raise ValidationError({"etapa_id": "Só podes assumir uma etapa em aberto."})
                if active_record is not None:
                    raise ValidationError(
                        {"etapa_id": "A etapa já tem um registo de execução ativo."}
                    )
                if action == "atribuir":
                    if not user_has_permission(request.user, GERIR_TRABALHOS):
                        raise PermissionDenied(
                            "Só quem pode gerir trabalhos pode atribuir etapas."
                        )
                    collaborator = self.get_collaborator(data["colaborador_id"])
                else:
                    if get_user_role(request.user) != COLLABORATOR:
                        raise PermissionDenied("Só um colaborador pode assumir uma etapa.")
                    collaborator = self.get_collaborator(request.user.pk)
                self.assign_stage(work, stage, collaborator, request, now, action)
                return Response({"detail": "Etapa atribuída com sucesso."})

            if stage.estado not in ("em_progresso", "standby"):
                raise ValidationError({"etapa_id": "A etapa não está em execução."})
            self.check_assignment(request, stage, active_record, latest_record)

            previous_state = stage.estado
            if action == "standby":
                if active_record is None:
                    raise ValidationError(
                        {"etapa_id": "A etapa não tem um responsável ativo para suspender."}
                    )
                active_record.resultado = "standby"
                active_record.justificacao_standby = data["justificacao"].strip()
                active_record.data_fim = now
                active_record.save(
                    update_fields=("resultado", "justificacao_standby", "data_fim")
                )
                stage.estado = "standby"
                work.estado = "standby"
                work.justificacao_standby = data["justificacao"].strip()
                work.atualizado_em = now
                stage.atualizada_em = now
                stage.save(update_fields=("estado", "atualizada_em"))
                self.sync_work_state(
                    work,
                    stages,
                    now,
                    standby_justification=data["justificacao"].strip(),
                )
                self.record_audit(
                    request,
                    work,
                    stage,
                    action,
                    previous_state,
                    now,
                    {"justificacao": data["justificacao"].strip()},
                )
                return Response({"detail": "Etapa colocada em standby."})

            if action == "retomar":
                if (
                    stage.estado != "standby"
                    or latest_record is None
                    or latest_record.resultado != "standby"
                ):
                    raise ValidationError({"etapa_id": "A etapa não está em standby."})
                self.assign_stage(
                    work,
                    stage,
                    latest_record.encaminhado_para or latest_record.colaborador,
                    request,
                    now,
                    action,
                    previous_state=previous_state,
                )
                return Response({"detail": "Etapa retomada."})

            if action == "cancelar":
                if active_record is not None:
                    active_record.resultado = "rejeitado"
                    active_record.data_fim = now
                    active_record.save(update_fields=("resultado", "data_fim"))
                stage.estado = "pendente"
                stage.atualizada_em = now
                stage.save(update_fields=("estado", "atualizada_em"))
                self.sync_work_state(work, stages, now)
                self.record_audit(request, work, stage, action, previous_state, now)
                return Response({"detail": "Etapa reaberta para ser assumida."})

            if action == "concluir":
                if stage.estado != "em_progresso":
                    raise ValidationError(
                        {"etapa_id": "Retoma a etapa antes de a concluir."}
                    )
                next_stage = None
                next_collaborator = None
                if data.get("etapa_seguinte_id") is not None:
                    next_stage = next(
                        (
                            item
                            for item in stages
                            if item.pk == data["etapa_seguinte_id"]
                        ),
                        None,
                    )
                    if (
                        next_stage is None
                        or not next_stage.ativa
                        or next_stage.estado != "pendente"
                        or next_stage.pk == stage.pk
                    ):
                        raise ValidationError(
                            {"etapa_seguinte_id": "Seleciona outra etapa em aberto."}
                        )
                    next_collaborator = self.get_collaborator(
                        data["colaborador_seguinte_id"]
                    )

                if active_record is not None:
                    active_record.resultado = "concluido"
                    active_record.data_fim = now
                    active_record.save(update_fields=("resultado", "data_fim"))
                stage.estado = "concluida"
                stage.atualizada_em = now
                stage.save(update_fields=("estado", "atualizada_em"))
                if next_stage is not None:
                    self.assign_stage(
                        work,
                        next_stage,
                        next_collaborator,
                        request,
                        now,
                        "atribuir_seguinte",
                    )
                else:
                    self.sync_work_state(work, stages, now)
                self.record_audit(
                    request,
                    work,
                    stage,
                    action,
                    previous_state,
                    now,
                    {
                        "etapa_seguinte_id": next_stage.pk if next_stage else None,
                        "colaborador_seguinte_id": (
                            next_collaborator.pk if next_collaborator else None
                        ),
                    },
                )
                return Response({"detail": "Etapa concluída."})

            raise ValidationError({"acao": "Ação de etapa desconhecida."})


class TrabalhoFicheiroUploadView(APIView):
    permission_classes = (IsLaboratoryStaff,)
    max_file_size = 25 * 1024 * 1024
    file_types = {
        ".jpg": ("image/jpeg", "fotografia", lambda data: data.startswith(b"\xff\xd8\xff")),
        ".jpeg": ("image/jpeg", "fotografia", lambda data: data.startswith(b"\xff\xd8\xff")),
        ".png": ("image/png", "fotografia", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
        ".gif": ("image/gif", "fotografia", lambda data: data.startswith((b"GIF87a", b"GIF89a"))),
        ".webp": (
            "image/webp",
            "fotografia",
            lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
        ),
        ".pdf": (
            "application/pdf",
            "documento",
            lambda data: data.startswith(b"%PDF-"),
        ),
        ".stl": ("model/stl", "documento", None),
        ".obj": ("model/obj", "documento", None),
        ".ply": ("application/octet-stream", "documento", None),
        ".3mf": ("model/3mf", "documento", None),
    }

    def post(self, request, pk):
        work = get_object_or_404(staff_work_queryset(request.user), pk=pk)
        serializer = TrabalhoFicheiroUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded_file = serializer.validated_data["ficheiro"]
        if uploaded_file.size > self.max_file_size:
            raise ValidationError({"ficheiro": "O ficheiro não pode exceder 25 MB."})

        original_name = str(uploaded_file.name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not original_name:
            raise ValidationError({"ficheiro": "O ficheiro tem de ter um nome válido."})
        extension = os.path.splitext(original_name)[1].lower()
        file_type = self.file_types.get(extension)
        if file_type is None:
            raise ValidationError(
                {
                    "ficheiro": (
                        "Usa uma imagem JPG, PNG, GIF ou WebP, um PDF, "
                        "ou um ficheiro STL, OBJ, PLY ou 3MF."
                    )
                }
            )
        mime_type, category, signature_check = file_type
        if signature_check is not None:
            signature = uploaded_file.read(12)
            uploaded_file.seek(0)
            if not signature_check(signature):
                raise ValidationError(
                    {"ficheiro": "O conteúdo não corresponde ao formato selecionado."}
                )

        storage_key = f"trabalhos/{work.pk}/{uuid.uuid4().hex}{extension}"
        saved_key = default_storage.save(storage_key, uploaded_file)
        try:
            with transaction.atomic():
                file_record = Ficheiro.objects.create(
                    trabalho=work,
                    enviado_por=request.user,
                    nome_original=original_name[:255],
                    chave_armazenamento=saved_key,
                    tipo_mime=mime_type,
                    categoria=category,
                    tamanho_bytes=uploaded_file.size,
                    visivel_cliente=serializer.validated_data["visivel_cliente"],
                    enviado_em=timezone.now(),
                )
        except DatabaseError:
            default_storage.delete(saved_key)
            raise

        return Response(
            {
                "id": file_record.pk,
                "nome": file_record.nome_original,
                "categoria": file_record.categoria,
                "tamanho_bytes": file_record.tamanho_bytes,
                "visivel_cliente": file_record.visivel_cliente,
                "enviado_em": file_record.enviado_em,
                "url": (
                    f"/api/v1/trabalhos/{work.pk}/"
                    f"ficheiros/{file_record.pk}/download/"
                ),
            },
            status=201,
        )


class TrabalhoFicheiroDownloadView(APIView):
    permission_classes = (HasLaboratoryProfile,)

    def get(self, request, pk, file_id):
        files = Ficheiro.objects.filter(trabalho_id=pk)
        if get_user_role(request.user) == CLIENT:
            files = files.filter(
                trabalho__encomenda__cliente__utilizador_id=request.user.pk,
                visivel_cliente=True,
            )
        else:
            files = files.filter(trabalho__in=staff_work_queryset(request.user))
        file_record = get_object_or_404(files, pk=file_id)
        try:
            file_handle = default_storage.open(file_record.chave_armazenamento, "rb")
        except FileNotFoundError as exc:
            raise NotFound("O ficheiro não está disponível no armazenamento.") from exc
        return FileResponse(
            file_handle,
            as_attachment=True,
            filename=file_record.nome_original,
            content_type=file_record.tipo_mime or "application/octet-stream",
        )


class TrabalhoFicheiroDeleteView(APIView):
    permission_classes = (IsLaboratoryStaff,)

    def delete(self, request, pk, file_id):
        work = get_object_or_404(staff_work_queryset(request.user), pk=pk)
        file_record = get_object_or_404(
            Ficheiro,
            pk=file_id,
            trabalho=work,
        )
        now = timezone.now()
        with transaction.atomic():
            file_record.delete()
            Auditoria.objects.create(
                utilizador=request.user,
                trabalho=work,
                origem="backoffice",
                entidade="ficheiro",
                entidade_id=file_id,
                acao="eliminar",
                detalhes={
                    "acao": "eliminar",
                    "nome": file_record.nome_original,
                    "visivel_cliente": file_record.visivel_cliente,
                },
                data_hora=now,
            )
            default_storage.delete(file_record.chave_armazenamento)
        return Response(status=204)


class TrabalhoCreateView(generics.CreateAPIView):
    serializer_class = TrabalhoCreateSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = CRIAR_TRABALHOS

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if data.get("client_id"):
            cliente = get_object_or_404(Cliente, pk=data["client_id"])
        else:
            cliente = Cliente.objects.filter(ativo=True).order_by("id").first()
            if cliente is None:
                cliente = Cliente.objects.order_by("id").first()
        if cliente is None:
            raise ValidationError({"client_id": "Não existe nenhum cliente disponível."})
        if data.get("doctor_id"):
            get_object_or_404(Colaborador, pk=data["doctor_id"])

        if connection.vendor == "postgresql":
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT trabalho_id, encomenda_id, tipo_trabalho_id
                        FROM core_criar_trabalho(
                            %s, %s, %s, %s, %s, %s, %s, %s::text[], %s,
                            %s, %s, %s, %s, %s, %s::integer[]
                        )
                        """,
                        [
                            cliente.pk,
                            request.user.pk,
                            data.get("patient_name", ""),
                            data.get("patient_age"),
                            data.get("patient_sex", "outro"),
                            data.get("work_type", ""),
                            data.get("nature", ""),
                            data.get("materials", []),
                            data.get("material", ""),
                            data.get("shade", ""),
                            data.get("notes", ""),
                            data.get("deadline"),
                            data.get("consultation_date"),
                            data.get("priority", "Normal"),
                            data.get("tooth_numbers", []),
                        ],
                    )
                    work_id, order_id, work_type_id = cursor.fetchone()

            return Response(
                {
                    "id": work_id,
                    "encomenda_id": order_id,
                    "tipo_trabalho_id": work_type_id,
                    "estado": "Em Processamento",
                    "warnings": (
                        [
                            "O médico responsável não foi guardado: a base atual não tem uma relação de médico com o trabalho."
                        ]
                        if data.get("doctor_id")
                        else []
                    ),
                },
                status=201,
            )

        now = timezone.now()
        work_type_name = data.get("work_type", "").strip() or "Não especificado"
        with transaction.atomic():
            work_type = TipoTrabalho.objects.filter(nome__iexact=work_type_name).first()
            if work_type is None:
                work_type = TipoTrabalho.objects.create(
                    nome=work_type_name,
                    descricao=None,
                    ativo=True,
                )

            encomenda = Encomenda.objects.create(
                cliente=cliente,
                criada_por=request.user,
                aceite_por=request.user,
                paciente_nome=data.get("patient_name", "").strip() or "Paciente por identificar",
                paciente_idade=data.get("patient_age"),
                paciente_sexo=data.get("patient_sex", "outro"),
                estado="aceite",
                data_criacao=now,
                data_aceitacao=now,
            )
            observations = data.get("notes", "").strip()
            if data.get("priority") == "Urgente":
                observations = f"[Urgente] {observations}".strip()
            material_names = []
            seen_materials = set()
            for name in data.get("materials", []):
                clean_name = name.strip()
                normalized_name = clean_name.casefold()
                if clean_name and normalized_name not in seen_materials:
                    material_names.append(clean_name)
                    seen_materials.add(normalized_name)
            legacy_material = data.get("material", "").strip()
            if legacy_material and legacy_material.casefold() not in seen_materials:
                material_names.append(legacy_material)
            shade = data.get("shade", "").strip()

            trabalho = Trabalho.objects.create(
                encomenda=encomenda,
                tipo_trabalho=work_type,
                natureza=data.get("nature", "").strip() or "Não especificada",
                estado="em_progresso",
                cor=shade or None,
                data_limite=data.get("deadline"),
                data_proxima_consulta=data.get("consultation_date"),
                observacoes=observations or None,
                criado_em=now,
                atualizado_em=now,
            )

            for template in TemplateEtapa.objects.filter(
                tipo_trabalho=work_type
            ).order_by("ordem", "pk"):
                EtapaTrabalho.objects.create(
                    trabalho=trabalho,
                    template_etapa=template,
                    nome=template.nome_etapa,
                    ordem=template.ordem,
                    estado="pendente",
                    ativa=template.ativa,
                    criada_em=now,
                    atualizada_em=now,
                )

            for material_name in material_names:
                material, _ = Material.objects.get_or_create(
                    nome=material_name,
                    defaults={"descricao": None, "ativo": True},
                )
                TrabalhoMaterial.objects.get_or_create(
                    trabalho=trabalho,
                    material=material,
                )

            for tooth_number in data.get("tooth_numbers", []):
                TrabalhoDente.objects.get_or_create(
                    trabalho=trabalho,
                    numero_dente=tooth_number,
                )

        return Response(
            {
                "id": trabalho.id,
                "encomenda_id": encomenda.id,
                "tipo_trabalho_id": work_type.id,
                "estado": "Em Processamento",
                "warnings": (
                    ["O médico responsável não foi guardado: a base atual não tem uma relação de médico com o trabalho."]
                    if data.get("doctor_id")
                    else []
                ),
            },
            status=201,
        )


class PermissaoColaboradorListCreateView(generics.ListCreateAPIView):
    serializer_class = PermissaoColaboradorSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_ADMINISTRADORES

    def get_queryset(self):
        return PermissaoColaborador.objects.filter(
            colaborador_id=self.kwargs["colaborador_id"]
        ).order_by("codigo")

    def perform_create(self, serializer):
        colaborador = get_object_or_404(
            Colaborador,
            pk=self.kwargs["colaborador_id"],
        )
        if connection.vendor == "postgresql":
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_conceder_permissao_colaborador(%s, %s, %s)",
                        [
                            colaborador.pk,
                            serializer.validated_data["codigo"],
                            self.request.user.pk,
                        ],
                    )
                    permission_id = cursor.fetchone()[0]
                serializer.instance = PermissaoColaborador.objects.get(
                    pk=permission_id
                )
        else:
            serializer.save(
                colaborador=colaborador,
                concedida_por=self.request.user,
            )


class PermissaoColaboradorDeleteView(generics.DestroyAPIView):
    serializer_class = PermissaoColaboradorSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = GERIR_ADMINISTRADORES
    lookup_field = "codigo"

    def get_queryset(self):
        return PermissaoColaborador.objects.filter(
            colaborador_id=self.kwargs["colaborador_id"]
        )

    def perform_destroy(self, instance):
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT core_revogar_permissao_colaborador(%s, %s)",
                    [instance.colaborador_id, instance.codigo],
                )
                revoked = cursor.fetchone()[0]
            if not revoked:
                raise NotFound("A permissão já não existe.")
        else:
            instance.delete()


class EncomendaRececaoListView(generics.ListAPIView):
    serializer_class = EncomendaRececaoSerializer
    permission_classes = (HasDelegatedPermission,)
    permission_code = RECECAO_TRABALHOS

    def get_queryset(self):
        return (
            Encomenda.objects.filter(
                Q(estado="pendente", data_aceitacao__isnull=True)
                | Q(estado="Em Avaliação", data_aceitacao__isnull=True)
            )
            .select_related("cliente")
            .prefetch_related(
                "trabalho_set__tipo_trabalho",
                "trabalho_set__trabalhomaterial_set__material",
                "trabalho_set__trabalhodente_set",
            )
            .order_by("data_criacao")
        )


class EncomendaRececaoAcceptView(APIView):
    permission_classes = (HasDelegatedPermission,)
    permission_code = RECECAO_TRABALHOS

    def post(self, request, pk):
        now = timezone.now()
        with transaction.atomic():
            order = get_object_or_404(
                Encomenda.objects.select_for_update().select_related("cliente"),
                pk=pk,
            )
            if (
                order.estado not in ("pendente", "Em Avaliação")
                or order.data_aceitacao is not None
            ):
                raise ValidationError(
                    {"detail": "Este pedido já não está a aguardar análise."}
                )
            work = (
                Trabalho.objects.select_for_update()
                .filter(encomenda=order)
                .select_related("tipo_trabalho")
                .first()
            )
            if work is None:
                raise ValidationError(
                    {"detail": "O pedido não tem os dados de trabalho necessários."}
                )

            order.estado = "aceite"
            order.aceite_por = request.user
            order.data_aceitacao = now
            order.save(
                update_fields=("estado", "aceite_por", "data_aceitacao")
            )

            work.estado = "em_progresso"
            work.atualizado_em = now
            work.save(update_fields=("estado", "atualizado_em"))

            used_template_ids = EtapaTrabalho.objects.filter(
                trabalho=work,
                template_etapa__isnull=False,
            ).values_list("template_etapa_id", flat=True)
            templates = TemplateEtapa.objects.filter(
                tipo_trabalho=work.tipo_trabalho,
                ativa=True,
            ).exclude(pk__in=used_template_ids).order_by("ordem", "pk")
            for template in templates:
                EtapaTrabalho.objects.create(
                    trabalho=work,
                    template_etapa=template,
                    nome=template.nome_etapa,
                    ordem=template.ordem,
                    estado="pendente",
                    ativa=True,
                    criada_em=now,
                    atualizada_em=now,
                )

            if order.cliente.utilizador_id:
                Notificacao.objects.create(
                    utilizador_id=order.cliente.utilizador_id,
                    trabalho=work,
                    tipo="trabalho_atualizado",
                    titulo="Pedido aceite",
                    conteudo=f"O pedido #{order.pk} foi aceite pelo laboratório.",
                    criada_em=now,
                )

        return Response(
            {
                "encomenda_id": order.pk,
                "trabalho_id": work.pk,
                "estado": "Aceite",
            }
        )
