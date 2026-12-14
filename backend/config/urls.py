from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse
from django.urls import include, path, re_path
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

# En producción el mismo servicio sirve el frontend compilado: cualquier ruta que no sea de la API,
# del admin ni un archivo (WhiteNoise ya los sirvió) devuelve index.html y React Router la resuelve.
if getattr(settings, "FRONTEND_DIST", ""):
    _index = Path(settings.FRONTEND_DIST) / "index.html"

    def spa_index(request, path=""):
        return FileResponse(_index.open("rb"), content_type="text/html")

    urlpatterns.append(re_path(r"^(?!api/|admin/|static/).*$", spa_index))
