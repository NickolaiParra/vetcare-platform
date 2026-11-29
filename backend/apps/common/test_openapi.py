"""La documentación OpenAPI se genera completa, sin errores ni advertencias (T04, NFR_30)."""

import pytest
import yaml
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_esquema_valido_sin_advertencias(tmp_path):
    path = tmp_path / "schema.yml"
    # --fail-on-warn hace fallar la prueba si algún endpoint queda mal documentado.
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(path))
    schema = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert schema["info"]["title"] == "VetCare API"
    assert "/api/accounts/login/" in schema["paths"]
    assert "jwtAuth" in schema["components"]["securitySchemes"]


@pytest.mark.parametrize("url", ["/api/schema/", "/api/docs/", "/api/redoc/"])
def test_documentacion_publica(client, url):
    assert client.get(url).status_code == 200
