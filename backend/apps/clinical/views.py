"""Vistas (endpoints) del módulo Historia clínica.

Solo validan la entrada, llaman a services y responden.
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission
from apps.accounts.serializers import ErrorSerializer
from apps.accounts.services import BusinessRuleError
from apps.clients.models import Pet

from . import services, species_fields
from .models import AuditAction
from .serializers import (
    AvailableVaccineSerializer,
    ConsultationDetailSerializer,
    ConsultationFormSerializer,
    ConsultationWriteSerializer,
    CorrectionSerializer,
    OwnerPetSummarySerializer,
    PatientHistorySerializer,
    VaccinationSerializer,
    VaccinationWriteSerializer,
)

# El veterinario escribe la historia; el asistente también la consulta (FR_21).
WRITE_ROLES = (RoleName.VETERINARIAN,)
READ_ROLES = (RoleName.VETERINARIAN, RoleName.ASSISTANT)


def _error(detail: str, code: str, http_status: int) -> Response:
    return Response({"detail": detail, "code": code}, status=http_status)


@extend_schema(
    summary="Formulario de la consulta según la especie",
    parameters=[OpenApiParameter("pet", OpenApiTypes.UUID, required=True, description="Mascota")],
    responses={200: ConsultationFormSerializer, 400: ErrorSerializer, 404: ErrorSerializer},
)
@api_view(["GET"])
@permission_classes([HasRole(*READ_ROLES)])
def consultation_form(request):
    """Campos propios de la especie y rangos normales de signos vitales (FR_19, BR_10)."""
    pet_id = request.query_params.get("pet")
    if not pet_id:
        return _error(
            "Indica la mascota con ?pet=<id>.", "missing_pet", status.HTTP_400_BAD_REQUEST
        )
    try:
        pet = Pet.objects.select_related("species", "owner").filter(pk=pet_id).first()
    except DjangoValidationError:
        pet = None
    if pet is None:
        return _error("La mascota no existe.", "not_found", status.HTTP_404_NOT_FOUND)
    form = {"pet": pet, **species_fields.form_for(pet.species)}
    return Response(ConsultationFormSerializer(form).data)


@extend_schema_view(
    retrieve=extend_schema(summary="Ver una consulta con sus versiones"),
    create=extend_schema(
        summary="Abrir una consulta",
        description=(
            "Con `prescriptions`, cada medicamento descuenta del inventario lo que se entrega, "
            "empezando por el lote que vence primero y sin lotes vencidos. Si alguno no alcanza, "
            "no se guarda nada y responde 400."
        ),
        request=ConsultationWriteSerializer,
        responses={201: ConsultationDetailSerializer, 400: ErrorSerializer},
    ),
    correct=extend_schema(
        summary="Corregir una consulta (crea una versión nueva)",
        request=CorrectionSerializer,
        responses={201: ConsultationDetailSerializer, 400: ErrorSerializer},
    ),
)
class ConsultationViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Ficha clínica por especie (FR_19–FR_21, BR_10, BR_11).

    No hay edición ni borrado: una corrección crea una versión nueva y la anterior se conserva.
    """

    permission_classes = [RoleActionPermission]
    role_permissions = {
        "create": WRITE_ROLES,
        "correct": WRITE_ROLES,
        "retrieve": READ_ROLES,
    }
    serializer_class = ConsultationDetailSerializer

    def get_queryset(self):
        return services.consultation_queryset()

    def retrieve(self, request, *args, **kwargs):
        record = self.get_object()
        services.log_access(request.user, [record], AuditAction.VIEW)  # NFR_20, BR_12
        return Response(self.get_serializer(record).data)

    def create(self, request):
        data = ConsultationWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        pet = values.pop("pet")
        try:
            record = services.open_consultation(pet=pet, veterinarian=request.user, **values)
        except BusinessRuleError as exc:  # p. ej. un medicamento sin stock suficiente (BR_15)
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        record = self.get_queryset().get(pk=record.pk)
        return Response(ConsultationDetailSerializer(record).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def correct(self, request, pk=None):
        record = self.get_object()
        data = CorrectionSerializer(data=request.data, record=record)
        data.is_valid(raise_exception=True)
        try:
            new = services.correct_consultation(
                record, veterinarian=request.user, **data.validated_data
            )
        except BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        new = self.get_queryset().get(pk=new.pk)
        return Response(ConsultationDetailSerializer(new).data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Historial clínico del paciente",
    responses={200: PatientHistorySerializer, 404: ErrorSerializer},
)
@api_view(["GET"])
@permission_classes([HasRole(*READ_ROLES)])
def patient_history(request, pet_id):
    """Alergias y consultas anteriores del paciente (FR_21, FR_24).

    Cada consulta aparece en su última versión, y las vacunas con su próxima dosis. Cada
    consulta mostrada queda en la bitácora como vista (NFR_20, BR_12).
    """
    pet = Pet.objects.select_related("species", "owner").filter(pk=pet_id).first()
    if pet is None:
        return _error("La mascota no existe.", "not_found", status.HTTP_404_NOT_FOUND)
    consultations = list(services.patient_history(pet))
    services.attach_prescriptions(consultations)
    services.log_access(request.user, consultations, AuditAction.VIEW)
    history = {
        "patient": pet,
        "consultations": consultations,
        "vaccinations": services.vaccinations_of(pet),
    }
    return Response(PatientHistorySerializer(history).data)


# --- Vacunas (FR_26, FR_27, BR_14, US_VET_03) -------------------------------------------

# El veterinario y el asistente registran las vacunas aplicadas (FR_26).
VACCINATION_ROLES = (RoleName.VETERINARIAN, RoleName.ASSISTANT)


@extend_schema(
    summary="Vacunas con lotes disponibles",
    responses={200: AvailableVaccineSerializer(many=True)},
)
@api_view(["GET"])
@permission_classes([HasRole(*VACCINATION_ROLES)])
def available_vaccines(request):
    """Vacunas activas y sus lotes con dosis y sin vencer, para escoger al registrar."""
    return Response(AvailableVaccineSerializer(services.available_vaccines(), many=True).data)


@extend_schema(
    summary="Registrar una vacuna aplicada",
    request=VaccinationWriteSerializer,
    responses={201: VaccinationSerializer, 400: ErrorSerializer, 404: ErrorSerializer},
)
@api_view(["POST"])
@permission_classes([HasRole(*VACCINATION_ROLES)])
def register_vaccination(request, pet_id):
    """Guarda la vacuna con su lote y fecha, calcula la próxima dosis y descuenta la dosis."""
    pet = Pet.objects.filter(pk=pet_id).first()
    if pet is None:
        return _error("La mascota no existe.", "not_found", status.HTTP_404_NOT_FOUND)
    data = VaccinationWriteSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        vaccination = services.register_vaccination(
            pet=pet, administered_by=request.user, **data.validated_data
        )
    except BusinessRuleError as exc:
        return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
    vaccination = services.vaccinations_of(pet).get(pk=vaccination.pk)
    return Response(VaccinationSerializer(vaccination).data, status=status.HTTP_201_CREATED)


# --- Portal del propietario (US_OWNER_02) -----------------------------------------------


@extend_schema(
    summary="Resumen médico de mi mascota",
    description=(
        "Para el portal: datos de la mascota, sus consultas (motivo, diagnóstico, tratamiento y "
        "receta), "
        "sus vacunas con la próxima dosis y, si está hospitalizada, su estado actual. Solo el "
        "propietario y solo de sus mascotas; otra mascota responde 404."
    ),
    responses={200: OwnerPetSummarySerializer, 404: ErrorSerializer},
)
@api_view(["GET"])
@permission_classes([HasRole(RoleName.OWNER)])
def my_pet_summary(request, pet_id):
    """Resumen médico de una mascota del propietario en sesión. Cada consulta mostrada queda en
    la bitácora como vista (NFR_20, BR_12), igual que en el historial del personal."""
    pet = services.owner_pet(request.user, pet_id)
    if pet is None:
        return _error("La mascota no existe.", "not_found", status.HTTP_404_NOT_FOUND)
    consultations = list(services.patient_history(pet))
    services.attach_prescriptions(consultations)
    services.log_access(request.user, consultations, AuditAction.VIEW)
    summary = {
        "patient": pet,
        "consultations": consultations,
        "vaccinations": services.vaccinations_of(pet),
        "hospitalization": services.active_hospitalization(pet),
    }
    return Response(OwnerPetSummarySerializer(summary).data)
