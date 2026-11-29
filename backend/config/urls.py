from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/", include("apps.common.urls")),
    path("api/accounts/", include("apps.accounts.urls")),
    path("api/clients/", include("apps.clients.urls")),
    path("api/clinical/", include("apps.clinical.urls")),
    path("api/scheduling/", include("apps.scheduling.urls")),
    path("api/inventory/", include("apps.inventory.urls")),
    path("api/hospitalization/", include("apps.hospitalization.urls")),
]
