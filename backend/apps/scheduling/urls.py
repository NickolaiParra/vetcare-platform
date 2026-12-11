from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("appointments", views.AppointmentViewSet, basename="appointment")
router.register("schedules", views.VeterinarianScheduleViewSet, basename="veterinarian-schedule")
router.register("time-off", views.VeterinarianTimeOffViewSet, basename="veterinarian-time-off")

urlpatterns = [
    path("available-slots/", views.available_slots, name="available-slots"),
    *router.urls,
]
