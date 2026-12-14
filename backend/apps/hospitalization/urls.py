from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("hospitalizations", views.HospitalizationViewSet, basename="hospitalization")

urlpatterns = [
    path("cages/", views.occupancy_map, name="occupancy-map"),
    *router.urls,
]
