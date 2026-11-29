"""Vistas (endpoints) del módulo Clientes y pacientes.

Solo validan la entrada, llaman a services y responden.
"""

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole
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


class OwnerViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Registro de propietarios y de sus mascotas (FR_16, FR_18, BR_08, BR_09).

    El listado y la búsqueda llegan con T19.
    """

    permission_classes = [HasRole(*REGISTRATION_ROLES)]
    serializer_class = OwnerSerializer

    def get_queryset(self):
        return services.owner_detail_queryset()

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
