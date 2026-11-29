from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.clients.models import ContactChannel

from .models import RoleName, User


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SlugRelatedField(many=True, read_only=True, slug_field="role_name")

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "is_active", "roles"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)


# --- Gestión del personal ------------------------------------------------------------


class StaffSerializer(serializers.ModelSerializer):
    """Salida: cuenta del personal con sus roles."""

    roles = serializers.SlugRelatedField(many=True, read_only=True, slug_field="role_name")
    is_locked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone",
            "is_active",
            "is_locked",
            "roles",
            "created_at",
            "last_login",
        ]
        read_only_fields = fields

    def get_is_locked(self, user: User) -> bool:
        return user.is_locked()


def _validate_new_password(value: str) -> str:
    try:
        password_validation.validate_password(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from exc
    return value


class StaffWriteSerializer(serializers.Serializer):
    """Entrada para crear (todo obligatorio) o editar (todo opcional) una cuenta."""

    first_name = serializers.CharField(max_length=50)
    last_name = serializers.CharField(max_length=50)
    email = serializers.EmailField(max_length=255)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=RoleName.choices), allow_empty=False
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def __init__(self, *args, creating: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        if not creating:
            for field in self.fields.values():
                field.required = False
            self.fields["password"].allow_blank = True

    def validate_password(self, value: str) -> str:
        return _validate_new_password(value) if value else value


# --- Cuentas de propietarios ---------------------------------------------------------


def _require_terms(value: bool) -> bool:
    if not value:
        raise serializers.ValidationError(
            "Debes aceptar la política de tratamiento de datos y los términos de uso."
        )
    return value


class OwnerRegisterSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=50)
    last_name = serializers.CharField(max_length=50)
    national_id = serializers.RegexField(
        r"^[0-9A-Za-z-]{5,20}$",
        max_length=20,
        error_messages={"invalid": "Escribe una cédula válida (solo números y letras)."},
    )
    email = serializers.EmailField(max_length=255)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    preferred_contact_channel = serializers.ChoiceField(
        choices=ContactChannel.choices, required=False
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    accept_terms = serializers.BooleanField()

    def validate_accept_terms(self, value: bool) -> bool:
        return _require_terms(value)

    def validate_password(self, value: str) -> str:
        return _validate_new_password(value)


class InvitationActivateSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    accept_terms = serializers.BooleanField()

    def validate_accept_terms(self, value: bool) -> bool:
        return _require_terms(value)

    def validate_password(self, value: str) -> str:
        return _validate_new_password(value)


# --- Respuestas (solo para documentar la API en OpenAPI) ------------------------------


class SessionSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="Token de acceso (JWT). Dura 5 minutos.")
    refresh = serializers.CharField(help_text="Token para renovar la sesión.")
    user = UserSerializer()


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class ErrorSerializer(serializers.Serializer):
    detail = serializers.CharField(help_text="Mensaje para mostrar al usuario.")
    code = serializers.CharField(help_text="Código del error, p. ej. invalid_credentials.")


class InvitationSerializer(serializers.Serializer):
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()
