from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("owners", views.OwnerViewSet, basename="owner")
router.register("species", views.SpeciesViewSet, basename="species")

urlpatterns = router.urls
