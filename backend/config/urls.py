from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.common.urls")),
    path("api/accounts/", include("apps.accounts.urls")),
    path("api/clients/", include("apps.clients.urls")),
    path("api/clinical/", include("apps.clinical.urls")),
    path("api/scheduling/", include("apps.scheduling.urls")),
    path("api/inventory/", include("apps.inventory.urls")),
    path("api/hospitalization/", include("apps.hospitalization.urls")),
]
