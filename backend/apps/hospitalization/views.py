"""Vistas (endpoints) del módulo Hospitalización.

Solo validan la entrada, llaman a services y responden.
"""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission
from apps.accounts.serializers import ErrorSerializer
from apps.accounts.services import BusinessRuleError

from . import services
from .serializers import (
    AdmissionSerializer,
    CageMapSerializer,
    DischargeSerializer,
    HospitalizationSerializer,
)

# El veterinario interna y da de alta; el asistente ve el mapa (FR_42–FR_47).
WRITE_ROLES = (RoleName.VETERINARIAN,)
READ_ROLES = (RoleName.VETERINARIAN, RoleName.ASSISTANT)


def _error(detail: str, code: str, http_status: int) -> Response:
    return Response({"detail": detail, "code": code}, status=http_status)


@extend_schema(
    summary="Mapa de ocupación de jaulas",
    responses={200: CageMapSerializer(many=True)},
)
@api_view(["GET"])
@permission_classes([HasRole(*READ_ROLES)])
def occupancy_map(request):
    """Todas las jaulas con su estado y, si está ocupada, el paciente y su estado de salud."""
    return Response(CageMapSerializer(services.occupancy_map(), many=True).data)


@extend_schema_view(
    list=extend_schema(
        summary="Hospitalizaciones",
        parameters=[
            OpenApiParameter(
                "active", OpenApiTypes.BOOL, description="Solo las internaciones en curso"
            ),
            OpenApiParameter("pet", OpenApiTypes.UUID, description="De una mascota"),
        ],
    ),
    retrieve=extend_schema(summary="Ver una hospitalización"),
    create=extend_schema(
        summary="Internar un paciente",
        request=AdmissionSerializer,
        responses={201: HospitalizationSerializer, 400: ErrorSerializer},
    ),
    discharge=extend_schema(
        summary="Dar de alta",
        request=DischargeSerializer,
        responses={200: HospitalizationSerializer, 400: ErrorSerializer},
    ),
)
class HospitalizationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Ingreso a jaula libre y alta que la libera (US_VET_05, BR_23, BR_24, BR_26)."""

    permission_classes = [RoleActionPermission]
    role_permissions = {
        "list": READ_ROLES,
        "retrieve": READ_ROLES,
        "create": WRITE_ROLES,
        "discharge": WRITE_ROLES,
    }
    serializer_class = HospitalizationSerializer

    def get_queryset(self):
        queryset = services.hospitalization_queryset()
        params = self.request.query_params
        if params.get("active") in ("true", "1"):
            queryset = queryset.filter(discharge_date__isnull=True)
        elif params.get("active") in ("false", "0"):
            queryset = queryset.filter(discharge_date__isnull=False)
        if params.get("pet"):
            queryset = queryset.filter(pet_id=params["pet"])
        return queryset

    def create(self, request):
        data = AdmissionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            hospitalization = services.admit(veterinarian=request.user, **data.validated_data)
        except BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        hospitalization = services.hospitalization_queryset().get(pk=hospitalization.pk)
        return Response(
            HospitalizationSerializer(hospitalization).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def discharge(self, request, pk=None):
        hospitalization = self.get_object()
        data = DischargeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.discharge(hospitalization, **data.validated_data)
        except BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        hospitalization = services.hospitalization_queryset().get(pk=hospitalization.pk)
        return Response(HospitalizationSerializer(hospitalization).data)
