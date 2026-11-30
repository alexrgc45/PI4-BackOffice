from django.contrib.auth.hashers import check_password
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken

from core.models import (
    Cliente,
    Colaborador,
    Encomenda,
    Notificacao,
    PermissaoColaborador,
    TemplateEtapa,
    Trabalho,
    TipoTrabalho,
    Utilizador,
)

from .roles import get_user_permissions, get_user_role


class TokenObtainSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        try:
            user = Utilizador.objects.get(email=attrs["email"])
        except Utilizador.DoesNotExist as exc:
            raise AuthenticationFailed("Credenciais inválidas.") from exc

        if not user.ativo or not check_password(attrs["password"], user.password_hash):
            raise AuthenticationFailed("Credenciais inválidas.")

        refresh = RefreshToken.for_user(user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "user": {
                "id": user.pk,
                "email": user.email,
            },
        }


class CurrentUserSerializer(serializers.ModelSerializer):
    perfil = serializers.SerializerMethodField()
    permissoes = serializers.SerializerMethodField()

    class Meta:
        model = Utilizador
        fields = ("id", "email", "ativo", "perfil", "permissoes")
        read_only_fields = fields

    def get_perfil(self, user):
        return get_user_role(user)

    def get_permissoes(self, user):
        return get_user_permissions(user)


class AdminProfileSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=255)
    email = serializers.EmailField(source="utilizador.email")
    ativo = serializers.BooleanField(source="utilizador.ativo", read_only=True)

    def validate(self, attrs):
        email = attrs.get("utilizador", {}).get("email")
        if email is None:
            return attrs
        user = self.context["request"].user
        if Utilizador.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise serializers.ValidationError(
                {"detail": "Este e-mail já está associado a outra conta."}
            )
        return attrs

    def update(self, instance, validated_data):
        user_data = validated_data.pop("utilizador", {})
        profile_fields = []
        if "nome" in validated_data:
            instance.nome = validated_data["nome"]
            profile_fields.append("nome")
        if profile_fields:
            instance.save(update_fields=profile_fields)

        if user_data:
            user = instance.utilizador
            user.email = user_data["email"]
            user.atualizado_em = timezone.now()
            user.save(update_fields=("email", "atualizado_em"))
        elif profile_fields:
            user = instance.utilizador
            user.atualizado_em = timezone.now()
            user.save(update_fields=("atualizado_em",))
        return instance


class AdminPasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )
    confirm_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )

    def validate(self, attrs):
        user = self.context["user"]
        if not check_password(attrs["current_password"], user.password_hash):
            raise serializers.ValidationError(
                {"detail": "A palavra-passe atual está incorreta."}
            )
        if len(attrs["new_password"]) < 8:
            raise serializers.ValidationError(
                {"detail": "A nova palavra-passe deve ter pelo menos 8 caracteres."}
            )
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"detail": "A confirmação da palavra-passe não coincide."}
            )
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError(
                {"detail": "A nova palavra-passe deve ser diferente da atual."}
            )
        return attrs


class ClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = (
            "id",
            "nome",
            "nif",
            "email_contacto",
            "telefone",
            "tem_conta",
            "ativo",
        )
        read_only_fields = fields


class ColaboradorSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="pk", read_only=True)
    email = serializers.EmailField(source="utilizador.email", read_only=True)
    permissoes = serializers.SerializerMethodField()

    class Meta:
        model = Colaborador
        fields = ("id", "nome", "email", "ativo", "permissoes")
        read_only_fields = fields

    def get_permissoes(self, collaborator):
        return [permission.codigo for permission in collaborator.permissoes.all()]


class UtilizadorPendenteSerializer(serializers.ModelSerializer):
    nome = serializers.SerializerMethodField()
    perfil = serializers.SerializerMethodField()

    class Meta:
        model = Utilizador
        fields = ("id", "email", "nome", "perfil", "criado_em")
        read_only_fields = fields

    def get_nome(self, user):
        client = getattr(user, "cliente", None)
        if client is not None:
            return client.nome
        return user.colaborador.nome

    def get_perfil(self, user):
        if getattr(user, "cliente", None) is not None:
            return "Cliente"
        return "Colaborador"


class NotificacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacao
        fields = (
            "id",
            "tipo",
            "titulo",
            "conteudo",
            "trabalho",
            "criada_em",
            "lida_em",
        )
        read_only_fields = fields


class TipoTrabalhoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoTrabalho
        fields = ("id", "nome", "ativo")
        read_only_fields = fields


class TemplateEtapaSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemplateEtapa
        fields = ("id", "tipo_trabalho", "nome_etapa", "ordem", "ativa")
        read_only_fields = ("id", "tipo_trabalho")
        extra_kwargs = {
            "nome_etapa": {"trim_whitespace": True},
            "ordem": {"min_value": 1},
        }

    def validate_ordem(self, value):
        if self.instance is not None:
            highest_order = TemplateEtapa.objects.filter(
                tipo_trabalho_id=self.instance.tipo_trabalho_id
            ).aggregate(highest_order=Max("ordem"))["highest_order"] or 0
            if value > highest_order:
                raise serializers.ValidationError(
                    f"A ordem não pode ser superior a {highest_order}."
                )
        return value


class TemplateEtapaCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemplateEtapa
        fields = ("id", "tipo_trabalho", "nome_etapa", "ordem", "ativa")
        read_only_fields = ("id", "tipo_trabalho", "ordem", "ativa")
        extra_kwargs = {"nome_etapa": {"trim_whitespace": True}}


class TrabalhoSerializer(serializers.ModelSerializer):
    paciente_nome = serializers.CharField(source="encomenda.paciente_nome", read_only=True)
    cliente_nome = serializers.CharField(source="encomenda.cliente.nome", read_only=True)
    paciente_idade = serializers.IntegerField(
        source="encomenda.paciente_idade",
        read_only=True,
        allow_null=True,
    )
    paciente_sexo = serializers.CharField(
        source="encomenda.paciente_sexo",
        read_only=True,
        allow_null=True,
    )
    tipo_trabalho_nome = serializers.CharField(source="tipo_trabalho.nome", read_only=True)
    estado = serializers.SerializerMethodField()
    materiais = serializers.SerializerMethodField()

    class Meta:
        model = Trabalho
        fields = (
            "id",
            "encomenda",
            "cliente_nome",
            "paciente_nome",
            "paciente_idade",
            "paciente_sexo",
            "tipo_trabalho_nome",
            "natureza",
            "cor",
            "observacoes",
            "materiais",
            "estado",
            "data_limite",
            "data_proxima_consulta",
            "data_finalizacao",
            "criado_em",
        )
        read_only_fields = fields

    def get_materiais(self, trabalho):
        return [
            item.material.nome
            for item in trabalho.trabalhomaterial_set.all()
        ]

    def get_estado(self, trabalho):
        return {
            "pendente": "Por Iniciar",
            "em_progresso": "Em Processamento",
            "standby": "Em Espera",
            "concluido": "Concluído",
            "cancelado": "Cancelado",
        }.get(trabalho.estado, trabalho.estado)


class TrabalhoCreateSerializer(serializers.Serializer):
    client_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    doctor_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    patient_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="Paciente por identificar")
    patient_age = serializers.IntegerField(min_value=0, max_value=150, required=False, allow_null=True)
    patient_sex = serializers.ChoiceField(
        choices=("M", "F", "outro"),
        required=False,
        allow_null=True,
        default="outro",
    )
    work_type = serializers.CharField(max_length=150, required=False, allow_blank=True, default="Não especificado")
    nature = serializers.CharField(max_length=100, required=False, allow_blank=True, default="Não especificada")
    material = serializers.CharField(max_length=100, required=False, allow_blank=True)
    materials = serializers.ListField(
        child=serializers.CharField(max_length=100, allow_blank=False),
        required=False,
    )
    shade = serializers.CharField(max_length=50, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    deadline = serializers.DateField(required=False, allow_null=True)
    consultation_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=("Normal", "Urgente"), required=False, default="Normal")
    tooth_numbers = serializers.ListField(
        child=serializers.IntegerField(min_value=11, max_value=48),
        required=False,
    )


class NotaExecucaoCreateSerializer(serializers.Serializer):
    conteudo = serializers.CharField(max_length=5000, allow_blank=False)


class EtapaExecucaoActionSerializer(serializers.Serializer):
    acao = serializers.ChoiceField(
        choices=("atribuir", "assumir", "concluir", "cancelar", "standby", "retomar")
    )
    etapa_id = serializers.IntegerField(min_value=1, required=False)
    template_etapa_id = serializers.IntegerField(min_value=1, required=False)
    etapa_nome = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )
    colaborador_id = serializers.IntegerField(min_value=1, required=False)
    etapa_seguinte_id = serializers.IntegerField(min_value=1, required=False)
    colaborador_seguinte_id = serializers.IntegerField(min_value=1, required=False)
    justificacao = serializers.CharField(max_length=2000, required=False, allow_blank=True)

    def validate(self, attrs):
        action = attrs["acao"]
        is_assignment = action in ("atribuir", "assumir")
        has_stage = "etapa_id" in attrs
        has_template = "template_etapa_id" in attrs
        has_stage_name = "etapa_nome" in attrs
        if is_assignment and sum((has_stage, has_template, has_stage_name)) != 1:
            raise serializers.ValidationError(
                {"etapa_id": "Seleciona uma etapa disponível."}
            )
        if action == "assumir" and has_stage_name:
            raise serializers.ValidationError(
                {"etapa_nome": "Só um administrador pode criar uma etapa para o trabalho."}
            )
        if not is_assignment and (not has_stage or has_template or has_stage_name):
            raise serializers.ValidationError(
                {"etapa_id": "Indica a etapa a atualizar."}
            )
        if action == "atribuir" and "colaborador_id" not in attrs:
            raise serializers.ValidationError(
                {"colaborador_id": "Seleciona o colaborador responsável."}
            )
        if action != "atribuir" and "colaborador_id" in attrs:
            raise serializers.ValidationError(
                {"colaborador_id": "Este campo só se aplica à atribuição de uma etapa."}
            )
        next_stage = attrs.get("etapa_seguinte_id")
        next_collaborator = attrs.get("colaborador_seguinte_id")
        if action == "concluir" and (next_stage is None) != (next_collaborator is None):
            raise serializers.ValidationError(
                "Para encaminhar a etapa seguinte, seleciona a etapa e o colaborador."
            )
        if action != "concluir" and (
            next_stage is not None or next_collaborator is not None
        ):
            raise serializers.ValidationError(
                "A etapa seguinte só pode ser indicada ao concluir uma etapa."
            )
        if action == "standby" and not attrs.get("justificacao", "").strip():
            raise serializers.ValidationError(
                {"justificacao": "Indica o motivo para colocar a etapa em standby."}
            )
        if action != "standby" and "justificacao" in attrs:
            raise serializers.ValidationError(
                {"justificacao": "A justificação só se aplica à ação de standby."}
            )
        return attrs


class PermissaoColaboradorSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissaoColaborador
        fields = ("id", "codigo", "criada_em")
        read_only_fields = ("id", "criada_em")

    def create(self, validated_data):
        permission, _ = PermissaoColaborador.objects.get_or_create(
            colaborador=validated_data["colaborador"],
            codigo=validated_data["codigo"],
            defaults={"concedida_por": validated_data["concedida_por"]},
        )
        return permission


class EncomendaRececaoSerializer(serializers.ModelSerializer):
    cliente_nome = serializers.CharField(source="cliente.nome", read_only=True)

    class Meta:
        model = Encomenda
        fields = (
            "id",
            "cliente",
            "cliente_nome",
            "paciente_nome",
            "paciente_idade",
            "paciente_sexo",
            "estado",
            "data_criacao",
        )
        read_only_fields = fields
