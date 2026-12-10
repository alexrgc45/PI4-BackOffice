from django.contrib.auth.hashers import check_password, make_password
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from core.models import (
    Administrador,
    Cliente,
    Colaborador,
    Encomenda,
    EtapaTrabalho,
    Material,
    Mensagem,
    MedicoResponsavel,
    Notificacao,
    PermissaoColaborador,
    TemplateEtapa,
    Trabalho,
    TrabalhoDetalheView,
    TrabalhoDente,
    TrabalhoMaterial,
    TipoTrabalho,
    Utilizador,
    UtilizadorPendenteView,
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


class TokenRefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True)
    access = serializers.CharField(read_only=True)

    def validate(self, attrs):
        try:
            refresh = RefreshToken(attrs["refresh"])
        except TokenError as exc:
            raise AuthenticationFailed(
                "O token de sessão é inválido ou expirou."
            ) from exc

        issued_at = refresh.payload.get("iat")
        max_age = api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()
        if not isinstance(issued_at, int) or (
            timezone.now().timestamp() - issued_at >= max_age
        ):
            raise AuthenticationFailed("A sessão expirou.")

        user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
        if user_id is None:
            raise AuthenticationFailed(
                "O token de sessão não identifica um utilizador."
            )

        try:
            user = Utilizador.objects.get(
                **{api_settings.USER_ID_FIELD: user_id},
            )
        except Utilizador.DoesNotExist as exc:
            raise AuthenticationFailed("Utilizador inexistente.") from exc

        if not user.ativo:
            raise AuthenticationFailed("O utilizador está inativo.")

        return {"access": str(refresh.access_token)}


class CurrentUserSerializer(serializers.ModelSerializer):
    perfil = serializers.SerializerMethodField()
    permissoes = serializers.SerializerMethodField()
    nome = serializers.SerializerMethodField()

    class Meta:
        model = Utilizador
        fields = ("id", "email", "ativo", "perfil", "permissoes", "nome")
        read_only_fields = fields

    def get_perfil(self, user):
        return get_user_role(user)

    def get_permissoes(self, user):
        return get_user_permissions(user)

    def get_nome(self, user):
        role = get_user_role(user)
        profile_models = {
            "administrador": Administrador,
            "colaborador": Colaborador,
            "cliente": Cliente,
        }
        profile_model = profile_models.get(role)
        if profile_model is None:
            return user.email
        profile_name = profile_model.objects.filter(
            utilizador_id=user.pk
        ).values_list("nome", flat=True).first()
        return profile_name or user.email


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


class AdminAccessSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="utilizador_id", read_only=True)
    email = serializers.EmailField(source="utilizador.email", read_only=True)
    ativo = serializers.BooleanField(source="utilizador.ativo", read_only=True)

    class Meta:
        model = Administrador
        fields = ("id", "nome", "email", "ativo")
        read_only_fields = fields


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


class WorkReferenceClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = ("id", "nome")


class WorkReferenceCollaboratorSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="pk", read_only=True)

    class Meta:
        model = Colaborador
        fields = ("id", "nome")


class ClienteSerializer(serializers.ModelSerializer):
    email_contacto = serializers.SerializerMethodField()
    medicos_responsaveis = serializers.SlugRelatedField(
        many=True,
        read_only=True,
        slug_field="nome",
    )

    class Meta:
        model = Cliente
        fields = (
            "id",
            "nome",
            "medicos_responsaveis",
            "nif",
            "email_contacto",
            "telefone",
            "tem_conta",
            "ativo",
        )
        read_only_fields = fields

    def get_email_contacto(self, client):
        if client.email_contacto:
            return client.email_contacto
        if client.utilizador_id:
            return client.utilizador.email
        return None


class ClienteDetailSerializer(ClienteSerializer):
    class Meta(ClienteSerializer.Meta):
        fields = ClienteSerializer.Meta.fields + ("morada",)
        read_only_fields = fields


class ClientePortalProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = ("nome", "nif", "email_contacto", "telefone", "morada")

    def validate_nif(self, value):
        queryset = Cliente.objects.filter(nif=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("Este NIF já está associado a outra clínica.")
        return value


class MedicoResponsavelNamesField(serializers.ListField):
    def to_representation(self, value):
        if hasattr(value, "all"):
            value = value.all().values_list("nome", flat=True)
        return super().to_representation(value)


class AdminClienteCreateSerializer(serializers.ModelSerializer):
    nif = serializers.RegexField(
        regex=r"^[0-9]{9}$",
        min_length=9,
        max_length=9,
    )
    medicos_responsaveis = MedicoResponsavelNamesField(
        child=serializers.CharField(max_length=255),
        min_length=1,
    )
    email_contacto = serializers.EmailField(
        required=False,
        max_length=255,
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        min_length=8,
        max_length=128,
        required=False,
        allow_blank=True,
    )
    telefone = serializers.RegexField(
        regex=r"^[0-9]{9}$",
        required=False,
        allow_blank=True,
        allow_null=True,
        min_length=9,
        max_length=9,
    )
    morada = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    class Meta:
        model = Cliente
        fields = (
            "id",
            "nome",
            "medicos_responsaveis",
            "nif",
            "email_contacto",
            "password",
            "telefone",
            "morada",
        )
        read_only_fields = ("id",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance is None:
            self.fields["email_contacto"].required = True
            self.fields["password"].required = True
            self.fields["password"].allow_blank = False

    def validate_nif(self, value):
        clients = Cliente.objects.filter(nif=value)
        if self.instance is not None:
            clients = clients.exclude(pk=self.instance.pk)
        if clients.exists():
            raise serializers.ValidationError(
                "Já existe um cliente com este NIF."
            )
        return value

    def validate_email_contacto(self, value):
        value = value.strip().lower()
        users = Utilizador.objects.filter(email__iexact=value)
        if self.instance is not None and self.instance.utilizador_id:
            users = users.exclude(pk=self.instance.utilizador_id)
        if users.exists():
            raise serializers.ValidationError(
                "Este e-mail já está associado a uma conta."
            )
        return value

    def validate(self, attrs):
        if self.instance is not None and not self.instance.utilizador_id:
            email = attrs.get("email_contacto", self.instance.email_contacto)
            password = attrs.get("password")
            errors = {}
            if not email:
                errors["email_contacto"] = (
                    "Indique um e-mail para criar a conta deste cliente."
                )
            if not password:
                errors["password"] = (
                    "Defina uma password para criar a conta deste cliente."
                )
            if errors:
                raise serializers.ValidationError(errors)
        return attrs

    def validate_medicos_responsaveis(self, names):
        normalized_names = [name.casefold() for name in names]
        if len(normalized_names) != len(set(normalized_names)):
            raise serializers.ValidationError(
                "Cada médico responsável só pode ser adicionado uma vez."
            )
        return names

    @transaction.atomic
    def create(self, validated_data):
        doctor_names = validated_data.pop("medicos_responsaveis")
        password = validated_data.pop("password")
        now = timezone.now()
        user = Utilizador.objects.create(
            email=validated_data["email_contacto"],
            password_hash=make_password(password),
            ativo=validated_data.get("ativo", True),
            criado_em=now,
            atualizado_em=now,
        )
        validated_data["utilizador"] = user
        validated_data["tem_conta"] = True
        validated_data.setdefault("ativo", True)
        client = super().create(validated_data)
        MedicoResponsavel.objects.bulk_create(
            [
                MedicoResponsavel(cliente=client, nome=name)
                for name in doctor_names
            ]
        )
        return client

    @transaction.atomic
    def update(self, instance, validated_data):
        doctor_names = validated_data.pop("medicos_responsaveis", None)
        password = validated_data.pop("password", "")
        email_was_submitted = "email_contacto" in validated_data
        client = super().update(instance, validated_data)
        if not client.utilizador_id:
            now = timezone.now()
            client.utilizador = Utilizador.objects.create(
                email=client.email_contacto,
                password_hash=make_password(password),
                ativo=client.ativo,
                criado_em=now,
                atualizado_em=now,
            )
            client.tem_conta = True
            client.save(update_fields=("utilizador", "tem_conta"))
        else:
            user = client.utilizador
            user_fields = []
            if email_was_submitted and user.email != client.email_contacto:
                user.email = client.email_contacto
                user_fields.append("email")
            if password:
                user.password_hash = make_password(password)
                user_fields.append("password_hash")
            if user_fields:
                user.atualizado_em = timezone.now()
                user_fields.append("atualizado_em")
                user.save(update_fields=user_fields)
        if doctor_names is not None:
            instance.medicos_responsaveis.all().delete()
            MedicoResponsavel.objects.bulk_create(
                [
                    MedicoResponsavel(cliente=instance, nome=name)
                    for name in doctor_names
                ]
            )
        return client


class ColaboradorSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="pk", read_only=True)
    email = serializers.EmailField(source="utilizador.email", read_only=True)
    permissoes = serializers.SerializerMethodField()

    class Meta:
        model = Colaborador
        fields = (
            "id",
            "nome",
            "email",
            "telefone",
            "funcao_especialidade",
            "ativo",
            "permissoes",
        )
        read_only_fields = fields

    def get_permissoes(self, collaborator):
        return [permission.codigo for permission in collaborator.permissoes.all()]


class CollaboratorPermissionCodesField(serializers.ListField):
    def __init__(self, **kwargs):
        super().__init__(
            child=serializers.ChoiceField(choices=PermissaoColaborador.Codigo.choices),
            **kwargs,
        )

    def get_attribute(self, instance):
        return [
            permission.codigo
            for permission in instance.permissoes.all()
        ]


class AdminPermissionCollaboratorSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="pk", read_only=True)
    email = serializers.EmailField(source="utilizador.email", read_only=True)
    permissoes = CollaboratorPermissionCodesField(read_only=True)

    class Meta:
        model = Colaborador
        fields = ("id", "nome", "email", "ativo", "permissoes")
        read_only_fields = fields


class AdminColaboradorCreateSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=255)
    email = serializers.EmailField(max_length=255)
    telefone = serializers.CharField(max_length=50)
    funcao_especialidade = serializers.CharField(max_length=150)
    ativo = serializers.BooleanField(default=True)
    permissoes = CollaboratorPermissionCodesField(
        required=False,
        default=list,
    )

    def validate_email(self, value):
        value = value.strip().lower()
        if Utilizador.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Este e-mail já está associado a outra conta."
            )
        return value


class AdminColaboradorUpdateSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="pk", read_only=True)
    email = serializers.EmailField(source="utilizador.email", max_length=255)
    permissoes = CollaboratorPermissionCodesField(required=False)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        min_length=8,
        max_length=128,
        required=False,
        allow_blank=True,
    )

    class Meta:
        model = Colaborador
        fields = (
            "id",
            "nome",
            "email",
            "telefone",
            "funcao_especialidade",
            "ativo",
            "permissoes",
            "password",
        )
        extra_kwargs = {
            "telefone": {"required": False, "allow_blank": True, "allow_null": True},
            "funcao_especialidade": {
                "required": False,
                "allow_blank": True,
                "allow_null": True,
            },
            "ativo": {"required": False},
        }

    def validate_email(self, value):
        value = value.strip().lower()
        users = Utilizador.objects.filter(email__iexact=value).exclude(
            pk=self.instance.utilizador_id
        )
        if users.exists():
            raise serializers.ValidationError(
                "Este e-mail já está associado a outra conta."
            )
        return value

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if self.context.get("permission_only"):
            return {
                field: representation[field]
                for field in ("id", "nome", "email", "ativo", "permissoes")
            }
        return representation

    @transaction.atomic
    def update(self, instance, validated_data):
        user_data = validated_data.pop("utilizador", {})
        permission_codes = validated_data.pop("permissoes", None)
        email = user_data.get("email")
        password = validated_data.pop("password", "")
        collaborator = super().update(instance, validated_data)
        user = collaborator.utilizador
        user_fields = []

        if email is not None and user.email != email:
            user.email = email
            user_fields.append("email")
        if password:
            user.password_hash = make_password(password)
            user_fields.append("password_hash")
        if user.ativo != collaborator.ativo:
            user.ativo = collaborator.ativo
            user_fields.append("ativo")
        if user_fields:
            user.atualizado_em = timezone.now()
            user_fields.append("atualizado_em")
            user.save(update_fields=user_fields)

        if permission_codes is not None:
            self._sync_permissions(collaborator, permission_codes)
            if hasattr(collaborator, "_prefetched_objects_cache"):
                collaborator._prefetched_objects_cache.pop("permissoes", None)

        return collaborator

    def _sync_permissions(self, collaborator, permission_codes):
        current_codes = set(
            collaborator.permissoes.values_list("codigo", flat=True)
        )
        requested_codes = set(permission_codes)
        request = self.context.get("request")

        for code in current_codes - requested_codes:
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_revogar_permissao_colaborador(%s, %s)",
                        [collaborator.pk, code],
                    )
                    revoked = cursor.fetchone()[0]
                if not revoked:
                    raise serializers.ValidationError(
                        {"permissoes": "Não foi possível revogar a permissão."}
                    )
            else:
                collaborator.permissoes.filter(codigo=code).delete()

        for code in requested_codes - current_codes:
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT core_conceder_permissao_colaborador(%s, %s, %s)",
                        [collaborator.pk, code, request.user.pk],
                    )
                    cursor.fetchone()
            else:
                PermissaoColaborador.objects.create(
                    colaborador=collaborator,
                    codigo=code,
                    concedida_por=request.user,
                )


class CollaboratorInvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        min_length=8,
        max_length=128,
    )
    confirm_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "A confirmação da password não coincide."}
            )
        return attrs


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


class UtilizadorPendenteViewSerializer(serializers.ModelSerializer):
    class Meta:
        model = UtilizadorPendenteView
        fields = ("id", "email", "nome", "perfil", "criado_em")
        read_only_fields = fields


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


class TrabalhoDentesSerializerMixin:
    def get_fields(self):
        fields = super().get_fields()
        view = self.context.get("view")
        if view is not None and getattr(view, "action", None) != "retrieve":
            fields.pop("dentes", None)
        return fields

    def get_dentes(self, trabalho):
        return list(
            TrabalhoDente.objects.filter(trabalho_id=trabalho.pk)
            .order_by("numero_dente")
            .values_list("numero_dente", flat=True)
        )


class TrabalhoSerializer(TrabalhoDentesSerializerMixin, serializers.ModelSerializer):
    dentes = serializers.SerializerMethodField()
    cliente_id = serializers.IntegerField(
        source="encomenda.cliente_id",
        read_only=True,
    )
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
            "cliente_id",
            "cliente_nome",
            "paciente_nome",
            "paciente_idade",
            "paciente_sexo",
            "tipo_trabalho_nome",
            "natureza",
            "cor",
            "observacoes",
            "materiais",
            "dentes",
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
        if (
            trabalho.encomenda.estado in ("pendente", "Em Avaliação")
            and trabalho.encomenda.data_aceitacao is None
        ):
            return "Em Avaliação"
        return {
            "pendente": "Por Iniciar",
            "em_progresso": "Em Processamento",
            "standby": "Em Espera",
            "concluido": "Concluído",
            "cancelado": "Cancelado",
        }.get(trabalho.estado, trabalho.estado)


class TrabalhoDetalheViewSerializer(
    TrabalhoDentesSerializerMixin,
    serializers.ModelSerializer,
):
    dentes = serializers.SerializerMethodField()
    encomenda = serializers.IntegerField(read_only=True)
    estado = serializers.SerializerMethodField()

    class Meta:
        model = TrabalhoDetalheView
        fields = (
            "id",
            "encomenda",
            "cliente_id",
            "cliente_nome",
            "paciente_nome",
            "paciente_idade",
            "paciente_sexo",
            "tipo_trabalho_nome",
            "natureza",
            "cor",
            "observacoes",
            "materiais",
            "dentes",
            "estado",
            "data_limite",
            "data_proxima_consulta",
            "data_finalizacao",
            "criado_em",
        )
        read_only_fields = fields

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
    visivel_cliente = serializers.BooleanField(required=False, default=False)


class TrabalhoFicheiroUploadSerializer(serializers.Serializer):
    ficheiro = serializers.FileField()
    visivel_cliente = serializers.BooleanField(required=False, default=False)


class ConteudoClienteVisibilitySerializer(serializers.Serializer):
    visivel_cliente = serializers.BooleanField()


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


VALID_TOOTH_NUMBERS = frozenset(
    (
        11, 12, 13, 14, 15, 16, 17, 18,
        21, 22, 23, 24, 25, 26, 27, 28,
        31, 32, 33, 34, 35, 36, 37, 38,
        41, 42, 43, 44, 45, 46, 47, 48,
    )
)


class ClientePedidoCreateSerializer(serializers.Serializer):
    paciente_nome = serializers.CharField(max_length=255, trim_whitespace=True)
    paciente_idade = serializers.IntegerField(
        min_value=0,
        max_value=150,
        required=False,
        allow_null=True,
    )
    paciente_sexo = serializers.ChoiceField(
        choices=("M", "F", "outro"),
        required=False,
        default="outro",
    )
    tipo_trabalho_id = serializers.PrimaryKeyRelatedField(
        source="tipo_trabalho",
        queryset=TipoTrabalho.objects.filter(ativo=True),
    )
    natureza = serializers.CharField(max_length=100, trim_whitespace=True)
    material_ids = serializers.PrimaryKeyRelatedField(
        source="materiais",
        queryset=Material.objects.filter(ativo=True),
        many=True,
        required=False,
    )
    dentes = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True,
        max_length=32,
    )
    cor = serializers.CharField(max_length=50, required=False, allow_blank=True)
    observacoes = serializers.CharField(
        max_length=5000,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    data_proxima_consulta = serializers.DateField(required=False, allow_null=True)
    data_limite = serializers.DateField(required=False, allow_null=True)
    prioridade = serializers.ChoiceField(
        choices=("Normal", "Urgente"),
        required=False,
        default="Normal",
    )

    def validate_paciente_nome(self, value):
        if not value:
            raise serializers.ValidationError("Indica o nome do paciente.")
        return value

    def validate_natureza(self, value):
        if not value:
            raise serializers.ValidationError("Indica a natureza do trabalho.")
        return value

    def validate_material_ids(self, value):
        ids = [material.pk for material in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Cada material só pode ser selecionado uma vez.")
        return value

    def validate_dentes(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("Cada dente só pode ser selecionado uma vez.")
        invalid_teeth = sorted(set(value) - VALID_TOOTH_NUMBERS)
        if invalid_teeth:
            raise serializers.ValidationError(
                f"Número de dente inválido: {', '.join(map(str, invalid_teeth))}."
            )
        return value


class PortalMessageCreateSerializer(serializers.Serializer):
    conteudo = serializers.CharField(max_length=10000, allow_blank=False, trim_whitespace=True)
    trabalho_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class AdminPortalMessageCreateSerializer(PortalMessageCreateSerializer):
    destinatario_id = serializers.IntegerField(min_value=1)


class PortalMessageSerializer(serializers.ModelSerializer):
    remetente_id = serializers.IntegerField(read_only=True)
    remetente_email = serializers.CharField(source="remetente.email", read_only=True)
    destinatario_id = serializers.IntegerField(read_only=True)
    destinatario_email = serializers.CharField(source="destinatario.email", read_only=True)
    trabalho_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Mensagem
        fields = (
            "id",
            "remetente_id",
            "remetente_email",
            "destinatario_id",
            "destinatario_email",
            "trabalho_id",
            "conteudo",
            "enviada_em",
            "lida_em",
        )
        read_only_fields = fields


class AdminWorkCreateSerializer(serializers.Serializer):
    cliente = serializers.PrimaryKeyRelatedField(
        queryset=Cliente.objects.filter(ativo=True)
    )
    paciente_nome = serializers.CharField(max_length=255, trim_whitespace=True)
    tipo_trabalho = serializers.PrimaryKeyRelatedField(
        queryset=TipoTrabalho.objects.filter(ativo=True)
    )
    materiais = serializers.ListField(
        child=serializers.CharField(max_length=150, trim_whitespace=True),
        required=False,
        allow_empty=True,
        max_length=20,
    )
    dentes = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True,
        max_length=32,
    )
    data_limite = serializers.DateField(required=False, allow_null=True)
    observacoes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
        trim_whitespace=True,
    )
    ficheiros = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        required=False,
        allow_empty=True,
        max_length=5,
    )

    valid_teeth = VALID_TOOTH_NUMBERS

    def validate_paciente_nome(self, value):
        if not value:
            raise serializers.ValidationError("Indica o nome do paciente.")
        return value

    def validate_materiais(self, value):
        if any(not material for material in value):
            raise serializers.ValidationError("Indica nomes de materiais válidos.")

        unique_materials = []
        seen = set()
        for material in value:
            normalized = material.casefold()
            if normalized not in seen:
                unique_materials.append(material)
                seen.add(normalized)
        return unique_materials

    def validate_ficheiros(self, value):
        max_file_size = 25 * 1024 * 1024
        max_total_size = 50 * 1024 * 1024
        if any(upload.size > max_file_size for upload in value):
            raise serializers.ValidationError(
                "Cada ficheiro pode ter no máximo 25 MB."
            )
        if sum(upload.size for upload in value) > max_total_size:
            raise serializers.ValidationError(
                "O tamanho total dos ficheiros não pode exceder 50 MB."
            )
        return value

    def validate_dentes(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("Cada dente só pode ser selecionado uma vez.")
        invalid_teeth = sorted(set(value) - self.valid_teeth)
        if invalid_teeth:
            raise serializers.ValidationError(
                f"Número de dente inválido: {', '.join(map(str, invalid_teeth))}."
            )
        return value

    def create(self, validated_data):
        client = validated_data["cliente"]
        work_type = validated_data["tipo_trabalho"]
        materials = validated_data.pop("materiais", [])
        teeth = validated_data.pop("dentes", [])
        created_by = validated_data.pop("criada_por")
        patient_name = validated_data.pop("paciente_nome")
        due_date = validated_data.pop("data_limite", None)
        notes = validated_data.pop("observacoes", "")
        now = timezone.now()

        order = Encomenda.objects.create(
            cliente=client,
            criada_por=created_by,
            paciente_nome=patient_name,
            estado="aceite",
            data_criacao=now,
        )
        work = Trabalho.objects.create(
            encomenda=order,
            tipo_trabalho=work_type,
            natureza="Prótese dentária",
            estado="pendente",
            data_limite=due_date,
            observacoes=notes,
            criado_em=now,
            atualizado_em=now,
        )

        for material_name in materials:
            material, _ = Material.objects.get_or_create(
                nome=material_name,
                defaults={"ativo": True},
            )
            if not material.ativo:
                raise serializers.ValidationError(
                    {"materiais": f'O material "{material_name}" está inativo.'}
                )
            TrabalhoMaterial.objects.create(
                trabalho=work,
                material=material,
                observacoes="",
            )

        for tooth_number in teeth:
            TrabalhoDente.objects.create(
                trabalho=work,
                numero_dente=tooth_number,
            )

        templates = TemplateEtapa.objects.select_for_update().filter(
            tipo_trabalho=work_type,
            ativa=True,
        ).order_by("ordem", "pk")
        for template in templates:
            EtapaTrabalho.objects.create(
                trabalho=work,
                template_etapa=template,
                nome=template.nome_etapa,
                ordem=template.ordem,
                estado="Por Iniciar",
                ativa=True,
                criada_em=now,
                atualizada_em=now,
            )

        return work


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
    estado = serializers.SerializerMethodField()
    trabalho_id = serializers.SerializerMethodField()
    tipo_trabalho = serializers.SerializerMethodField()
    natureza = serializers.SerializerMethodField()
    materiais = serializers.SerializerMethodField()
    dentes = serializers.SerializerMethodField()
    cor = serializers.SerializerMethodField()
    data_proxima_consulta = serializers.SerializerMethodField()
    data_limite = serializers.SerializerMethodField()
    observacoes = serializers.SerializerMethodField()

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
            "trabalho_id",
            "tipo_trabalho",
            "natureza",
            "materiais",
            "dentes",
            "cor",
            "data_proxima_consulta",
            "data_limite",
            "observacoes",
        )
        read_only_fields = fields

    def get_trabalho(self, order):
        return next(iter(order.trabalho_set.all()), None)

    def get_estado(self, order):
        return {
            "pendente": "Em Avaliação",
            "aceite": "Aceite",
        }.get(order.estado, order.estado)

    def get_trabalho_id(self, order):
        work = self.get_trabalho(order)
        return work.pk if work else None

    def get_tipo_trabalho(self, order):
        work = self.get_trabalho(order)
        return work.tipo_trabalho.nome if work else None

    def get_natureza(self, order):
        work = self.get_trabalho(order)
        return work.natureza if work else None

    def get_materiais(self, order):
        work = self.get_trabalho(order)
        if work is None:
            return []
        return [
            item.material.nome
            for item in work.trabalhomaterial_set.all()
        ]

    def get_dentes(self, order):
        work = self.get_trabalho(order)
        if work is None:
            return []
        return sorted(
            item.numero_dente
            for item in work.trabalhodente_set.all()
        )

    def get_cor(self, order):
        work = self.get_trabalho(order)
        return work.cor if work else None

    def get_data_proxima_consulta(self, order):
        work = self.get_trabalho(order)
        return work.data_proxima_consulta if work else None

    def get_observacoes(self, order):
        work = self.get_trabalho(order)
        return work.observacoes if work else None

    def get_data_limite(self, order):
        work = self.get_trabalho(order)
        return work.data_limite if work else None
