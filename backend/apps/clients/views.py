"""Vistas (endpoints) del módulo Clientes y pacientes.

Solo validan la entrada, llaman a services y responden.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission
from apps.accounts.serializers import ErrorSerializer
from apps.accounts.services import BusinessRuleError

from . import services
from .models import Species
from .serializers import (
    OwnerSerializer,
    OwnerWriteSerializer,
    PetSerializer,
    PetWriteSerializer,
    SpeciesSerializer,
)

# La recepción registra a los clientes (US_RECEPTIONIST_01); el administrador también puede.
REGISTRATION_ROLES = (RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR)
STAFF_ROLES = (
    RoleName.ADMINISTRATOR,
    RoleName.VETERINARIAN,
    RoleName.RECEPTIONIST,
    RoleName.ASSISTANT,
)


def _error(detail: str, code: str, http_status: int) -> Response:
    return Response({"detail": detail, "code": code}, status=http_status)


class SpeciesViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Especies que atiende la clínica, para escoger la de cada mascota."""

    permission_classes = [HasRole(*STAFF_ROLES)]
    serializer_class = SpeciesSerializer
    queryset = Species.objects.all()
    pagination_class = None


@extend_schema_view(
    list=extend_schema(
        summary="Buscar propietarios y pacientes",
        parameters=[
            OpenApiParameter(
                "search",
                str,
                description=(
                    "Nombre, apellido, cédula o nombre de mascota. Con varias palabras, "
                    "cada una debe coincidir con alguno de esos campos."
                ),
            )
        ],
    ),
    me=extend_schema(
        summary="Mi ficha de propietario",
        description=(
            "Ficha del propietario dueño de esta cuenta del portal, con sus mascotas: la usa el "
            "portal para escoger la mascota al solicitar cita (FR_30, US_OWNER_01). Solo el rol "
            "propietario."
        ),
        responses={200: OwnerSerializer, 404: ErrorSerializer},
    ),
)
class OwnerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Registro y búsqueda de propietarios y sus mascotas (FR_16, FR_18, FR_25, BR_08, BR_09).

    Búsqueda: ``?search=`` por nombre, apellido, cédula o nombre de mascota.
    """

    permission_classes = [RoleActionPermission]
    # Todo el personal clínico busca y consulta (FR_25); solo recepción y administración
    # registran (US_RECEPTIONIST_01). El portal solo lee la ficha propia (FR_30).
    role_permissions = {
        "list": STAFF_ROLES,
        "retrieve": STAFF_ROLES,
        "create": REGISTRATION_ROLES,
        "pets": REGISTRATION_ROLES,
        "me": [RoleName.OWNER],
    }
    serializer_class = OwnerSerializer

    def get_queryset(self):
        if self.action == "list":
            return services.search_owners(self.request.query_params.get("search", ""))
        return services.owner_detail_queryset()

    @action(detail=False, methods=["get"])
    def me(self, request):
        """Ficha del propietario vinculado a esta cuenta, con sus mascotas (FR_30, US_OWNER_01)."""
        # Misma consulta que el detalle: mascotas y especies precargadas, sin una por mascota.
        owner = services.owner_detail_queryset().filter(user=request.user).first()
        if owner is None:
            return _error(
                "Tu cuenta no tiene una ficha de propietario vinculada.",
                "not_found",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(OwnerSerializer(owner).data)

    def create(self, request):
        data = OwnerWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            owner = services.register_owner(**data.validated_data)
        except BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        owner = self.get_queryset().get(pk=owner.pk)
        return Response(OwnerSerializer(owner).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def pets(self, request, pk=None):
        """Vincula una mascota nueva a un propietario ya registrado (FR_18)."""
        owner = self.get_object()
        data = PetWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        pet = services.add_pet(owner, **data.validated_data)
        return Response(PetSerializer(pet).data, status=status.HTTP_201_CREATED)
