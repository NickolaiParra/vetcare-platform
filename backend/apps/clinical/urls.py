from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("consultations", views.ConsultationViewSet, basename="consultation")

urlpatterns = [
    path("consultation-form/", views.consultation_form, name="consultation-form"),
    path("pets/<uuid:pet_id>/history/", views.patient_history, name="patient-history"),
    path(
        "pets/<uuid:pet_id>/vaccinations/",
        views.register_vaccination,
        name="pet-vaccinations",
    ),
    path("vaccines/", views.available_vaccines, name="available-vaccines"),
    path("my-pets/<uuid:pet_id>/summary/", views.my_pet_summary, name="my-pet-summary"),
    *router.urls,
]
