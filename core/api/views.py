import os
import uuid

from django.contrib.auth.hashers import make_password
from django.core.files.storage import default_storage
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import F, Max, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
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
    IsLaboratoryStaff,
)
from .roles import (
    ADMINISTRATOR,
    CLIENT,
    COLLABORATOR,
    RECECAO_TRABALHOS,
    get_user_role,
)
from .serializers import (
    AdminPasswordChangeSerializer,
    AdminProfileSerializer,
    ClienteSerializer,
    ColaboradorSerializer,
    CurrentUserSerializer,
    EncomendaRececaoSerializer,
    EtapaExecucaoActionSerializer,
    NotaExecucaoCreateSerializer,
    PermissaoColaboradorSerializer,
    TokenObtainSerializer,
    TrabalhoSerializer,
    TrabalhoDetalheViewSerializer,
    TrabalhoCreateSerializer,
    NotificacaoSerializer,
    UtilizadorPendenteSerializer,
    UtilizadorPendenteViewSerializer,
    TemplateEtapaCreateSerializer,
    TemplateEtapaSerializer,
    TipoTrabalhoSerializer,
)

COLLABORATOR_HIDDEN_WORK_STATES = (
    "Em Avaliação",
    "Concluído",
    "Entregue",
    "concluido",
    "cancelado",
)


def staff_work_queryset(user):
    queryset = Trabalho.objects.all()
    role = get_user_role(user)
    if role == COLLABORATOR:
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


class ClienteListView(generics.ListAPIView):
    serializer_class = ClienteSerializer
    permission_classes = (IsAdministrator,)

    def get_queryset(self):
        return Cliente.objects.order_by("nome", "pk")


class ColaboradorListView(generics.ListAPIView):
    serializer_class = ColaboradorSerializer
    permission_classes = (IsAdministrator,)

    def get_queryset(self):
        return Colaborador.objects.select_related("utilizador").prefetch_related(
            "permissoes"
        ).order_by("nome", "pk")


class UtilizadorPendenteListView(generics.ListAPIView):
    serializer_class = UtilizadorPendenteSerializer
    permission_classes = (IsAdministrator,)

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
    permission_classes = (IsAdministrator,)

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
    permission_classes = (IsAdministrator,)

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
    permission_classes = (IsAdministrator,)

    def get_queryset(self):
        return TipoTrabalho.objects.order_by("nome", "pk")


class TemplateEtapaListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAdministrator,)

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
    permission_classes = (IsAdministrator,)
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
                return queryset.exclude(
                    estado__in=COLLABORATOR_HIDDEN_WORK_STATES
                ).order_by("-criado_em")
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
            return queryset.exclude(
                estado__in=COLLABORATOR_HIDDEN_WORK_STATES
            ).order_by("-criado_em")
        if role == CLIENT:
            return queryset.filter(
                encomenda__cliente__utilizador_id=user.pk
            ).order_by("-criado_em")
        return queryset.none()


class TrabalhoExecucaoView(APIView):
    permission_classes = (IsLaboratoryStaff,)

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

    def get(self, request, pk):
        trabalho = get_object_or_404(staff_work_queryset(request.user), pk=pk)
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
        notas = (
            Nota.objects.filter(trabalho=trabalho)
            .select_related("autor")
            .order_by("-criada_em", "-pk")
        )
        ficheiros = Ficheiro.objects.filter(trabalho=trabalho).order_by(
            "-enviado_em",
            "-pk",
        )
        return Response(
            {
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
                        "tamanho_bytes": ficheiro.tamanho_bytes,
                        "enviado_em": ficheiro.enviado_em,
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
                nota = Nota.objects.get(pk=note_id)
        else:
            now = timezone.now()
            nota = Nota.objects.create(
                trabalho=trabalho,
                autor=request.user,
                conteudo=serializer.validated_data["conteudo"],
                visivel_cliente=False,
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


class TrabalhoExecucaoEtapaView(APIView):
    permission_classes = (IsLaboratoryStaff,)

    def get_active_record(self, stage):
        return (
            RegistoEtapa.objects.select_for_update()
            .filter(etapa_trabalho=stage, data_fim__isnull=True)
            .select_related("colaborador", "encaminhado_para")
            .order_by("-data_inicio", "-pk")
            .first()
        )

    def get_latest_record(self, stage):
        return (
            RegistoEtapa.objects.select_for_update()
            .filter(etapa_trabalho=stage)
            .select_related("colaborador", "encaminhado_para")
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
        if get_user_role(request.user) == ADMINISTRATOR:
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
                if get_user_role(request.user) != ADMINISTRATOR:
                    raise PermissionDenied(
                        "Só um administrador pode criar uma etapa para o trabalho."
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
                    if get_user_role(request.user) != ADMINISTRATOR:
                        raise PermissionDenied("Só um administrador pode atribuir etapas.")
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
    max_file_size = 10 * 1024 * 1024
    image_types = {
        ".jpg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
        ".jpeg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
        ".png": ("image/png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
        ".gif": ("image/gif", lambda data: data.startswith((b"GIF87a", b"GIF89a"))),
        ".webp": (
            "image/webp",
            lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
        ),
    }

    def post(self, request, pk):
        work = get_object_or_404(staff_work_queryset(request.user), pk=pk)
        uploaded_file = request.FILES.get("ficheiro")
        if uploaded_file is None:
            raise ValidationError({"ficheiro": "Seleciona uma fotografia."})
        if uploaded_file.size > self.max_file_size:
            raise ValidationError({"ficheiro": "A fotografia não pode exceder 10 MB."})

        original_name = str(uploaded_file.name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not original_name:
            raise ValidationError({"ficheiro": "O ficheiro tem de ter um nome válido."})
        extension = os.path.splitext(original_name)[1].lower()
        image_type = self.image_types.get(extension)
        if image_type is None:
            raise ValidationError(
                {"ficheiro": "Usa uma fotografia JPG, PNG, GIF ou WebP."}
            )
        mime_type, signature_check = image_type
        signature = uploaded_file.read(12)
        uploaded_file.seek(0)
        if not signature_check(signature):
            raise ValidationError({"ficheiro": "O conteúdo não corresponde a uma imagem válida."})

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
                    categoria="fotografia",
                    tamanho_bytes=uploaded_file.size,
                    visivel_cliente=False,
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
                "enviado_em": file_record.enviado_em,
                "url": (
                    f"/api/v1/trabalhos/{work.pk}/"
                    f"ficheiros/{file_record.pk}/download/"
                ),
            },
            status=201,
        )


class TrabalhoFicheiroDownloadView(APIView):
    permission_classes = (IsLaboratoryStaff,)

    def get(self, request, pk, file_id):
        file_record = get_object_or_404(
            Ficheiro.objects.filter(
                trabalho__in=staff_work_queryset(request.user),
            ),
            pk=file_id,
            trabalho_id=pk,
        )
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


class TrabalhoCreateView(generics.CreateAPIView):
    serializer_class = TrabalhoCreateSerializer
    permission_classes = (IsAdministrator,)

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
                estado="pendente",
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
    permission_classes = (IsAdministrator,)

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
    permission_classes = (IsAdministrator,)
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
        return Encomenda.objects.filter(estado="Em Avaliação").select_related(
            "cliente"
        ).order_by("data_criacao")
